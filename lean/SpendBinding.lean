import Std

namespace Legacy124
/-- Each opening selection is part of the identity, even when two solutions
spend the same outpoint to identical outputs. The shared journal persists this binding
before returning a byte of the unlocking script. -/
structure Selection where
  vaultKey : BitVec 264
  lockingScriptHash : BitVec 256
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

/-- State consulted by the witness item handler. A freshly reviewed template
and a restored device both lack an endorsed candidate. -/
inductive Gate where
  | closed
  | selected (s : Selection) (released : Bool)

/-- Models the pinned receipt verification and byte-for-byte selection check.
A receipt recovered before candidate endorsement has no release effect. -/
def applyReceipt : Gate → Selection → Gate
  | .closed, _ => .closed
  | .selected approved _, receipt => .selected approved (decide (approved = receipt))

def itemSelection : Gate → Option Selection
  | .selected s true => some s
  | _ => none

/-- The signer independently checks the candidate for the reviewed spend.
A valid receipt attests the record committed by the journal for this vault.
These are assumptions at the cryptographic and storage boundaries. -/
inductive Reachable (checked : Selection → Prop) (record : Record) : Gate → Prop where
  | reset : Reachable checked record .closed
  | endorse {s} : checked s → Reachable checked record (.selected s false)
  | receipt {g s} : Reachable checked record g → record = .committed s →
      Reachable checked record (applyReceipt g s)

theorem release_requires_both {checked : Selection → Prop} {record : Record}
    {g : Gate} (reachable : Reachable checked record g) :
    (∀ s flag, g = .selected s flag → checked s) ∧
    (∀ s, itemSelection g = some s → checked s ∧ record = .committed s) := by
  induction reachable with
  | reset => simp [itemSelection]
  | endorse h => simp_all [itemSelection]
  | @receipt old receipt _ committed ih =>
    cases old with
    | closed => simp [applyReceipt, itemSelection]
    | selected proposed flag =>
      have valid := ih.1 proposed flag rfl
      by_cases same : proposed = receipt <;>
        simp_all [applyReceipt, itemSelection]

end Legacy124
