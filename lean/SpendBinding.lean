import Std

namespace Legacy124
/-- Each opening selection is part of the identity, even when two solutions
spend the same outpoint to identical outputs. The device persists this binding
before returning a byte of the unlocking script. -/
structure Selection where
  templateDigest : BitVec 256
  sequence : UInt32
  locktime : UInt32
  scalarIndices : Vector UInt8 5
  openingIndices : Vector UInt8 11
  deriving DecidableEq

inductive Record where
  | fresh
  | committed (selection : Selection)
  deriving DecidableEq

def reserve : Record → Selection → Option Record
  | .fresh, s => some (.committed s)
  | .committed old, s => if old = s then some (.committed old) else none

theorem retry_same (s : Selection) :
    reserve (.committed s) s = some (.committed s) := by simp [reserve]
theorem one_selection (old proposed : Selection) (next : Record)
    (accepted : reserve (.committed old) proposed = some next) :
    proposed = old ∧ next = .committed old := by
  by_cases h : old = proposed <;> simp_all [reserve]

end Legacy124
