import Std.Tactic

namespace Legacy124

abbrev q : Int := 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
abbrev lo : Int := 2 ^ 239
abbrev hi : Int := 2 ^ 241 - 1
abbrev radius : Int := 2 ^ 231 - 1

/-- An interval test on the canonical doubled digest difference. -/
def publicFilter (d : Int) : Prop :=
  (lo - radius ≤ d ∧ d ≤ hi + radius) ∨
  (q - hi - radius ≤ d ∧ d ≤ q - lo + radius)

/-- Necessary condition for either sign of the upstream short-signature predicate.
    Both short-signature widths in k5-124b-cs fit the same outer radius. -/
theorem covers (d s : Int) (canonical : 0 ≤ d ∧ d < q)
    (bounds : lo ≤ s ∧ s ≤ hi)
    (hit : ∃ t : Int, -radius ≤ t ∧ t ≤ radius ∧
       ((d + s - t) % q = 0 ∨ (d - s - t) % q = 0)) : publicFilter d := by
  obtain ⟨t, h₁, h₂, h⟩ := hit
  unfold publicFilter
  simp only [q, lo, hi, radius] at *
  omega
end Legacy124
