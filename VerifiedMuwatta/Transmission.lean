import VerifiedMuwatta.Text.B09
import VerifiedMuwatta.Chain

/-!
What a written chain does and does not give.

A chain in the Muwatta is a list of names: Malik, from one man, from another.
The text fixes the list. That each man in it received the report from the next
is a premise about the world, not a fact about the list. This module states
that premise, proves what follows from it, and shows by an invented case that
the list alone does not give it.

Nothing here says which chains of the Muwatta are in fact unbroken.
-/
namespace Muwatta.Transmission

/-- MODELING. `heard a b`: `a` received the report from `b`. -/
structure Hearing (P : Type) where
  heard : P → P → Prop

/-- The report passed to `a` from `c` through zero or more hearings: `a` and `c` stand in
every relation that holds between each person and himself and is carried back along a hearing.
This is the least such relation, stated without naming the steps. -/
def Reaches {P : Type} (h : Hearing P) (a c : P) : Prop :=
  ∀ R : P → P → Prop, (∀ x, R x x) → (∀ x y z, h.heard x y → R y z → R x z) → R a c

/-- Every neighbour in the list heard from the next one. -/
def Unbroken {P : Type} (h : Hearing P) : List P → Prop
  | [] => True
  | [_] => True
  | a :: b :: rest => h.heard a b ∧ Unbroken h (b :: rest)

/-- If the chain is unbroken, the report reached its first name from its last. -/
theorem unbroken_reaches {P : Type} (h : Hearing P) :
    ∀ (rest : List P) (a : P), Unbroken h (a :: rest) →
      Reaches h a ((a :: rest).getLast (List.cons_ne_nil a rest))
  | [], a, _ => fun _ here _ => here a
  | b :: rest, a, hu => fun R here step => by
      rw [List.getLast_cons (List.cons_ne_nil b rest)]
      exact step a b _ hu.1 (unbroken_reaches h rest b hu.2 R here step)

/-- An invented case with three people, numbered 0, 1 and 2, where only 0 heard from 1. -/
def sample : Hearing Nat := ⟨fun a b => a = 0 ∧ b = 1⟩

/-- Boundary case. The three can be written as a chain, and the chain is broken. -/
theorem listed_is_not_unbroken : ¬ Unbroken sample [0, 1, 2] :=
  fun h => absurd h.2.1.1 (by decide)

/-- In the invented case a report reaches a person only from himself, or reaches 0 from 1. -/
theorem sample_reaches {a c : Nat} (r : Reaches sample a c) : a = c ∨ (a = 0 ∧ c = 1) :=
  r (fun a c => a = c ∨ (a = 0 ∧ c = 1)) (fun _ => Or.inl rfl)
    (fun _ _ _ hxy hyz => hyz.elim (fun e => Or.inr ⟨hxy.1, e ▸ hxy.2⟩)
      (fun e => absurd (hxy.2.symm.trans e.1) (by decide)))

/-- Boundary case. Writing the three names in a row does not bring the report from 2 to 0. -/
theorem listed_does_not_reach : ¬ Reaches sample 0 2 :=
  fun h => (sample_reaches h).elim (fun e => absurd e (by decide)) (fun e => absurd e.2 (by decide))

/-- Boundary case for a report that names no one after Malik, as 9.65 does. A list of one
is unbroken under any account of who heard whom, so being unbroken says nothing there. -/
theorem one_name_is_always_unbroken {P : Type} (h : Hearing P) (a : P) : Unbroken h [a] :=
  trivial

/-- 9.65 says "it reached him" at token 4 and has no "from" after Malik's name. -/
theorem reported_with_no_chain :
    Link B09.r65 4 ["بلغه،"] ∧ ¬ ("عن" ∈ B09.r65.drop 3) :=
  ⟨rfl, by decide⟩

end Muwatta.Transmission
