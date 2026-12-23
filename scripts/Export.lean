import Lean
import VerifiedMuwatta

/-!
Read one fully qualified name per line and report each theorem from the freshly
built import root. Names are resolved in the environment, never by reading
proof text. Only the three ordinary foundations of Lean proofs are allowed.
A last line lists every theorem of the library, so the caller can find any
that the registers leave out.
-/

open Lean

run_cmd Lean.Elab.Command.liftTermElabM do
  let some file ← IO.getEnv "VERIFIED_MUWATTA_NAMES"
    | throwError "run via scripts/export.py"
  for line in ← IO.FS.lines file do
    let name := line.trimAscii.toString.toName
    let .thmInfo _ ← getConstInfo name
      | throwError "{name} is not a theorem"
    let some mod ← findModuleOf? name
      | throwError "missing module for {name}"
    unless (`VerifiedMuwatta).isPrefixOf mod do
      throwError "{name} is external to VerifiedMuwatta"
    let deps ← collectAxioms name
    for dep in deps do
      unless #[``propext, ``Quot.sound, ``Classical.choice].contains dep do
        throwError "{name} depends on {dep}"
    let some decl ← findDeclarationRanges? name
      | throwError "missing source range for {name}"
    let r := decl.range
    IO.println (Json.mkObj [
      ("theorem", toJson name.toString),
      ("module", toJson mod.toString),
      ("axioms", toJson (deps.map (·.toString))),
      ("start", toJson [r.pos.line, r.pos.column]),
      ("end", toJson [r.endPos.line, r.endPos.column])
    ]).compress
  let env ← getEnv
  let mut all : Array String := #[]
  for (name, info) in env.constants.toList do
    if let .thmInfo _ := info then
      -- Lean derives a few theorems for each structure or inductive type, named under it or its constructor.
      let derived := match env.find? name.getPrefix with
        | some (.ctorInfo _) => true
        | some (.inductInfo _) => true
        | _ => false
      if !name.isInternal && !derived then
        if let some idx := env.getModuleIdxFor? name then
          if (`VerifiedMuwatta).isPrefixOf env.header.moduleNames[idx.toNat]! then
            all := all.push name.toString
  IO.println (Json.mkObj [("all", toJson all)]).compress
