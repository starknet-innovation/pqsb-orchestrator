import Std

namespace Legacy124
/-- Each opening selection is part of the identity, even when two solutions
spend the same outpoint to identical outputs. The shared journal persists this binding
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

/-- Successful reservations in serialization order for a single vault.
Device resets have no effect on the shared record. -/
inductive Accepted : Record → List Selection → Record → Prop where
  | nil (r) : Accepted r [] r
  | cons : reserve r s = some mid → Accepted mid rest final →
      Accepted r (s :: rest) final

theorem restored_devices_agree {r : Record} {requests : List Selection} {final : Record}
    (history : Accepted r requests final) (s : Selection) (start : r = .committed s) :
    final = .committed s ∧ ∀ x ∈ requests, x = s := by
  induction history with
  | nil => simp_all
  | cons step _ ih =>
    subst_vars
    obtain ⟨rfl, rfl⟩ := one_selection _ _ _ step
    obtain ⟨last, same⟩ := ih rfl
    simp_all <;> assumption

end Legacy124
