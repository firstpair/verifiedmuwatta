/-!
A chain link as a position in a report.

A report is a list of tokens. A link is the run of tokens that names one
transmitter. The statement is about spelling and position only. Who the name
refers to is a separate question, recorded outside these checks.
-/
namespace Muwatta

/-- The tokens of `report` that start at `start` and are as many as `words`. -/
def wordsAt (report : List String) (start : Nat) (words : List String) : List String :=
  (report.drop start).take words.length

/-- The words stand in the report at that position. -/
def Link (report : List String) (start : Nat) (words : List String) : Prop :=
  wordsAt report start words = words

end Muwatta
