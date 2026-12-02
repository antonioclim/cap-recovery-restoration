# Recovery-preserving evolution: constructive results and proof obligations

Extends the finite one-shock semantics of T17–T20. B1–B10 retain their identifiers. The arguments are mathematical proofs, not mechanised proof-assistant certificates.

## B1. Contract and quantifier order

Let D be a finite fault alphabet and C=(C_1,...,C_n) a fixed labelled catalogue of subsets of D. The attainable union domain is L={union_{j in J} C_j : J subseteq {1,...,n}}. Empty and duplicate contexts are legal. A model M has a finite indexed collection of recovery rules i with support A_i subseteq D; non-negative integer preparation resource vector a_i=(1,a_i1,...,a_ih); total capacity/budget vector R=(K,B_1,...,B_h); and a deterministic observation partition Q. For a queried U subseteq D, write Q|U for its nonempty restricted cells. Define

    f_M(U)=1 iff there exists S subseteq available rules such that
        sum_{i in S} a_i <= R componentwise
        and for every Q-cell H with H intersect U nonempty,
            some i in S has H intersect U subseteq A_i.

This is the CAP one-shock model: the preparation S is chosen for the whole family before a single fault is realised, and the post-fault action depends only on its observation cell. No hidden post-fault changes to S. Each U represents alternative faults, not their simultaneous occurrence. Distinct model versions share D, C and resource-axis meanings; supports and observations may differ. The quotient from labelled families to U is exact under the established CAP assumptions. We use masks only as a finite encoding of subsets; the theory is not tied to machine word size.

Let M0 be the old model and Mbase the proposed new version. E is a finite catalogue of independently installable, once-only edits with non-negative additive installation costs w_e. The admissible edits used here add a rule (keeping every existing rule), increase preparation capacity, add a deterministic observation label (common refinement of the partition), or increase a component of the preparation budget. Installation costs are not the preparation costs. No edit consumes a shared preparation budget, disables a rule, changes fault identities or restricts another edit's applicability. Every subset X of E defines M_X. There is a separate functional-correctness obligation, and a separate relationship between executable implementation and abstract model; neither is discharged by the mathematical solver.

Define P=max_{subseteq}{U in L : f_M0(U)=1}. A single installed architecture X must satisfy

    G(X) := forall p in P, f_M_X(p)=1.
    X* in argmin_{X subseteq E, G(X)} sum_{e in X} w_e.

Preparations and policy witnesses may differ across p. Do not commute the quantifiers into one preparation for all old families. The central obligation is exists X forall p in P exists S_p forall faults d in p, with the nonanticipativity condition encoded by the partition. Functional preservation is additionally required for an actual activation.

**Lemma B1 (two monotonicities).** If U' subseteq U, then f_M(U)=1 implies f_M(U')=1. If X subseteq Y subseteq E, then f_M_X(U)=1 implies f_M_Y(U)=1.

Proof. Restrict a successful response to U'; every remaining cell is a subset of a formerly covered cell. For the edit order, existing rules and their resource costs persist, the resource budget cannot decrease, and a refined observation cell is a subset of a prior cell. The same preparation works after refinement. These properties hold under composition, so induction over added edits proves the second claim. In particular, feasibility on P is equivalent to feasibility on all old attainable feasible unions by finiteness. The model extends f to every subset of D even when a subset is not itself attainable. That extension is useful for obstruction proofs; it does not enlarge the admission obligation. QED.

## B2. Lower-order indistinguishability and exact repair-cost separation

Fix k>=2 and D={a_j,b_j:1<=j<=k}. The catalogue has singleton contexts. A transversal contains exactly one member of each pair. The old rules have even-parity transversals as supports, the new rules odd-parity transversals, with parity counting choices of b_j. Both have one preparation slot, one constant observation and a common preparation budget allowing two unit-resource rules (although capacity initially permits only one).

**Theorem B2.** Both versions have 2^(k-1) rules of support size k. All containment multiplicities on subsets U of order t<k coincide. Both have 3^k-2^(k-1) feasible unions. They lose and gain exactly 2^(k-1) feasible unions at order k, and have no losses at lower order. Under unit installation costs, restoring all old feasible unions by adding only rules with support cardinality at most k, keeping capacity one, has optimum 2^(k-1). If a unit slot increment and a binary observation refinement are available as additional edits, the joint optimum is two.

Proof. A subset containing both members of any pair is contained in no transversal. Otherwise its t fixed choices leave k-t free choices. For t<k, exactly half of those 2^(k-t) completions have each parity. For t=k, exactly one completion exists, of a definite parity. For t>k, containment is impossible. The full family of partial transversals has size 3^k (absent/a/b independently for each pair); each model excludes exactly half of the 2^k full transversals. With one preparation slot every feasible union must lie inside one rule support. Consequently the 2^(k-1) missing even transversals are distinct old maximal obligations. A newly added rule of size at most k that covers an old transversal must equal that transversal, so it cannot cover another old maximum. At least that many additions are necessary and restoring each missing rule is sufficient.

For joint compensation, let the probe label be one on {a_1,b_1} and zero elsewhere. For each old even transversal U, the refined cells are its singleton in pair 1 and its remaining k-1 members. Flip the first choice to obtain an odd support covering the larger cell; flip any other choice to obtain an odd support covering the singleton. The resulting two distinct rules fit the increased capacity and common resource budget. The same installed probe and capacity increment work for every old maximum; the actual preparation may vary. Capacity alone does not help a constant observation because no odd support contains an even transversal. The probe alone does not help when only one rule can be prepared. A single added rule restores at most one of at least two lost maxima. Thus no unit-cost single edit restores all, while the two-edit construction does. QED.

The cost ratio is 2^(k-2). This is exponential in the order parameter, not in the size of the explicit rule list, which is exponential too. The resource and installation cost units are abstract, not claims about physical price, time or energy. A rule covering more than k faults, a multi-slot edit, a different resource constraint, or non-unit edit prices can invalidate this exact ratio. The parity trade is classical combinatorics (see 7A priority register). The defensible candidate contribution is the exact repair-modality separation within the recovery contract, not invention of parity trades or proof of the absence of all competing methods.

**Corollary B2a (information restriction).** A detector whose complete input consists of support cardinalities, rule counts, preparation budgets, feasibility values and containment multiplicities for all U of order <k cannot be both sound and complete for inclusion of old feasible families in this class. Compare the old model with itself and with the odd model. The detector sees the same signatures but must give distinct answers. This statement does not apply to a detector with access to full rules or higher-order witnesses, or to generic testing with additional observables.

## B3. Recovery information need not identify the fault

Fix U, a prepared rule set S satisfying the resource limits (not necessarily recovering U) and initial observation Q. For each nonempty H=Q_o intersect U, define H_o as the inclusion-minimal nonempty B subseteq H for which no rule in S covers B. Let candidate probes p:D->L_p be deterministic, installed before the fault, with no change to the prepared resources. For a probe set X let sep_X(B) mean at least one selected probe is nonconstant on B.

**Theorem B3.** All refined observation cells have a common prepared response iff sep_X(B) for every B in union H_o.

Proof. If a refined cell has no covering rule, it contains a minimal uncovered subset B of the original cell; all selected probes are constant on B. Conversely, if all selected probes are constant on a minimal uncovered B, B remains in one refined cell, so no rule can cover that cell. Finiteness ensures the minimal subset exists. QED.

For fixed preparation this is a weighted hitting-set instance over the probe/obstruction incidence relation. A singleton obstruction is not separable and must be resolved by a physical rule/resource change. For multiple obligations with prescribed preparations, take the union of their obstruction families; with endogenous preparations, these families depend on the preparation and must not be frozen as if necessary across all possible preparations. Pairwise ambiguity is insufficient in the three-rule example {a,b},{a,c},{b,c}. More generally, k supports each missing one distinct fault from a k-fault universe make the whole universe the sole minimal obstruction; every proper subset is covered and any nonconstant binary observation separates the obstruction. This does not claim that sensor activation or task-oriented observation is new; compare Wang (2016) and Chen and Wei (2026).

## B4. A complete, independently checkable old boundary

A certificate supplies (i) a set P of positive attainable unions with preparation witnesses and explicit context-subset witnesses, pairwise incomparable under inclusion; (ii) a set N of negative unions with checked infeasibility proofs; and (iii) a binary context-coverage tree. At a tree node some contexts are selected (union L0) and some remain undecided (upper union H0=L0 union all undecided contexts). A positive leaf is valid if H0 subseteq p for a checked p in P; a negative leaf is valid if n subseteq L0 for a checked n in N. Otherwise a branch chooses an undecided context and supplies both exclusion and inclusion children. Branches may not repeat a decided context.

**Theorem B4.** A verified tree and the verified witnesses imply P is exactly the old maximal attainable feasible boundary. N need not be attainable; the producer uses minimal negative attainable unions. Empty catalogue, repeated contexts, overlapping contexts and unattainable subsets are treated without replacing L by the full power set.

Proof. Each labelled context subset follows a unique path and produces a union within the leaf interval. A positive leaf is sound by downward closure; a negative leaf is sound by contraposition. Thus every attainable feasible union is contained in a member of P. Since every p is attainable and feasible, and P is an antichain, no p can have a strictly larger attainable feasible superset; such a superset would be contained in another p'. Conversely any actual maximum must equal its containing p. QED. Finiteness gives a complete tree if all exact decisions are available. If the frontier itself is exponential (e.g. d individually supported faults, distinct observations, capacity floor(d/2)), certificates may remain exponential. The tree avoids a checker independently re-solving each family; it does not prove a polynomial dualisation algorithm. Generic monotone DNF duality and projected enumeration proof logging are antecedents.

## B5. Failure rectangles and cross-obligation cut reuse

For a failed patched model Y subseteq E and B subseteq D with f_M_Y(B)=0, define the rectangle

    R(Y,B) = { (X,U): X subseteq Y, B subseteq U }.

**Theorem B5.** Every pair in R(Y,B) is infeasible. If B subseteq p for at least one certified old maximum p, then every globally preserving X must hit E\Y:

    sum_{e in E\Y} x_e >= 1.

Proof. If f_M_X(U)=1, restrict to B by Lemma B1, then extend the edit set to Y by the same lemma. That implies f_M_Y(B)=1, a contradiction. For a preserving X, the anchor p would have to be feasible, so X cannot be contained in Y. QED.

An obstruction B can be unattainable as an independent catalogue union (e.g. old contexts {a,b} and {a,c}, B={a}) because the proof applies to the restriction of any actual policy covering an anchored attainable p. The checker must verify the anchor; a negative proof on a fault never contained in an old obligation imposes no repair cut. The same root proves failure for every old maximum containing B, with no duplicated semantic proof. The claim is about evidence reuse, not that every cut is used several times.

A generator can enlarge a failed X with a fixed failed p by greedily adding edits that leave p infeasible, obtaining inclusion-maximal Y for p; then shrink p by removing faults that leave it infeasible at Y, obtaining inclusion-minimal B. A rejected extension stays feasible under further additions, and a rejected deletion stays feasible under further deletions (Lemma B1). Hence Y remains maximal also for B; the rectangle is inclusion-maximal in the mixed order (larger Y, smaller B). Extremality strengthens the proof's applicability but is not necessary for soundness. The checker verifies a root failure and an anchor, not maximality/minimality. The independent small-suite audit explicitly checks immediate extensions and deletions.

A complete global monotone CNF can be defined by taking all inclusion-maximal failed edit sets Y for G. Equivalently, take the maximal elements among the union of all individual-obligation maximal failed sets. Each yields clause E\Y. All successful X satisfy every such clause; every failing X is contained in some maximal failure and violates its clause. These clauses form the irredundant prime monotone CNF: if a proper subset of a clause were an implicate, the associated strictly larger failed Y would contradict maximality; every other implicate contains a prime clause. This is a standard monotone-function duality specialised to G. The algorithm below need not enumerate this complete CNF: it only needs sufficient certified cuts to close the optimum. No claim is made that the proof enumerates every failure rectangle.

## B6. Negative proof objects over residual observation cells

For a fixed model, let a state (C,r) consist of a set of nonempty residual cells C and remaining resources r. Empty C is feasible. If C is nonempty, select its least encoded cell H. Consider each rule i such that H subseteq A_i and a_i <= r. Its successor is

    ( {K in C : K not subseteq A_i}, r-a_i ).

**Lemma B6.** A nonempty state is feasible iff at least one eligible successor is feasible.

Proof. Any feasible preparation must include a rule i covering H. Removing i from the preparation leaves a witness covering cells not covered by i and fits r-a_i. Conversely a feasible successor gives a preparation; adding i covers every removed cell. There is no need to remember rule IDs already chosen: each chosen rule covers no residual cell, so cannot be chosen for any subsequent pivot. Nonnegative resources preserve feasibility when unused rules are removed. A successor strictly reduces |C|. QED.

A negative proof is a set of claimed-false states, with the root present and every eligible successor of every reachable state present. The checker reconstructs eligibility and successor state from the independent model representation. Empty residual cells are never permitted as false. It rejects missing children, duplicate/unreachable nodes, malformed masks or resources and a feasible terminal branch. The strict decrease of |C| makes the graph acyclic; by induction all supplied reachable states are false. Conversely an infeasible root has such a finite closure, constructible by exhaustive eligible-branch expansion. The root has the original model's full resource vector and Q|U, not arbitrary supplied resource limits. States may be reused across multiple branches and old-negative roots of the same model. Proofs are bound to exact models; cross-model reuse requires separate validity checking.

For b cells, Rrules rules, h budget dimensions, and cap K, a loose state-count bound is 2^b (K+1) product_j (B_j+1). Each state inspects Rrules rules with subset and resource comparisons. This is exponential in b and pseudo-polynomial in numeric resource limits, not a polynomial bound in their bit length. The implementation uses sparse states rather than a dense array. The verifier checks the supplied state closure, not the generator's optimisation/search history. It is not a mechanically verified proof assistant.

## B7. Certified lower bounds and finite synthesis

Write C for the current collection of certified nonempty hitting clauses. The producer solves the relaxed weighted hitting-set master exactly. For residual clause family L, let V(L) be its optimum. Empty L has value zero; L containing the empty clause has value infinity. Otherwise choose a pivot clause H in L. Then

    V(L)=min_{e in H} [w_e + V({J in L : e not in J})].

Proof. Every hitting set chooses at least one e in H. Removing that e leaves a hitting set for residual clauses; costs are additive. Conversely joining e with an optimum residual hitting set is feasible, and e never appears in a residual clause. Nonnegative costs allow excluding superfluous edits. Each successor has strictly fewer clauses, and chosen edits cannot repeat, giving depth at most |E|. QED. A proof DAG of residual clauses and exact values is checked by independently reconstructing all successors and the min recurrence. Subsumed clauses can be removed at the root: satisfying a smaller clause satisfies its superset. No complete edit-mask enumeration is required by the checker, but the DAG may still be exponential.

A compact alternative is an integer packing lower bound. Let lambda_H>=0 for each certified clause and sum_{H containing e} lambda_H <= w_e for all e. For any hitting set X,

    sum_{e in X} w_e >= sum_H lambda_H * |X intersect H| >= sum_H lambda_H.

Thus an independently checked feasible patch with objective equal to the sum of weights is optimal. Integer weights are a sound sufficient certificate, not a complete lower-bound system: for unit-cost triangle clauses {1,2},{1,3},{2,3}, every integral packing has value at most one, while the hitting-set optimum is two. The exact recurrence supplies the missing proof. Rational/PB proof logging are additional alternatives, not implemented as verified backends here.

**Theorem B7 (global soundness and completeness under unlimited finite resources).** With a verified complete old boundary, verified failure roots anchoring every cut, and a feasible patch witness for every old maximum, equality between its cost and a checked master lower bound certifies global optimality over E. If the fully installed catalogue E fails an old obligation, the corresponding empty cut certifies impossibility. Missing, invalid or resource-limited evidence cannot yield either verified conclusion.

Proof. All genuine preserving patches satisfy all verified cuts (B5), so any certified master lower bound is also a lower bound for G. The checked patch attains it and preserves all old maxima (B4), hence all old feasible unions (B1). An empty cut makes preservation impossible by B5. For production, start with no cuts, choose an exact minimum-cost master candidate X, test each old p, and if p fails produce a failure rectangle (Y,B) containing (X,p), add E\Y and repeat. The new clause excludes X, so termination requires at most 2^|E| failing candidates. If a solution exists, every added cut admits it; the process cannot wrongly derive an empty cut. If none exists, the finite process eventually certifies impossibility; in this monotone domain E itself fails. No claim of polynomial synthesis. The finite generator can create all proof pieces (possibly large) using exact enumeration/recurrence, so the proof system is complete for this class with unlimited resources. QED.

The cut loop is logic-based Benders / implicit hitting set optimisation; the lower bound recurrence and packing are established techniques. The contribution sought is the specific composition of boundary completeness, anchored recovery obstruction and cost certification, together with the separation result B2 and executable validation. Do not claim a new generic optimisation or certificate calculus.

## B8. Direct exact pseudo-Boolean encoding (strong adversary)

Given the verified explicit P, introduce x_e for installation, y_{p,i} for preparation of every potential rule (base and candidate), and a_{p,d,i} for selecting rule i after fault d in p. Variables are binary. For every p and d, sum_i a_{p,d,i}=1, with a absent/zero outside support. Require a<=y, and for candidate rule i introduced by e require y_{p,i}<=x_e. Capacity and budget constraints are sums of y resource costs, bounded by base resources plus selected increments. For faults d,g in p with equal original observation labels, define L(d,g) as probes that distinguish d and g. Require for every i:

    a_{p,d,i} - a_{p,g,i} <= sum_{e in L(d,g)} x_e,
    a_{p,g,i} - a_{p,d,i} <= sum_{e in L(d,g)} x_e.

If no selected probe distinguishes them, the action vectors must agree. If a selected probe does distinguish them, each inequality is automatically satisfied by binary variables. Original distinct labels already distinguish the faults. Minimise sum_e w_e x_e.

**Theorem B8.** The encoding is feasible at fixed x iff G(X) holds; its optimum equals the compensation optimum. Proof: a successful policy provides the action/prepare assignment; conversely equality constraints make chosen actions a deterministic function of the refined observation cells, and all support/resource/availability constraints enforce feasibility. Independent preparation per old maximum is explicit. QED. Size is polynomial in |P|, |D|, potential rules, edit count and resource axes, but P may be exponential in the original input. This is a direct competitive formulation, not a straw-man enumeration baseline. The code exports integer OPB and implements a numerical diagnostic via SciPy/HiGHS; integer assignments are independently evaluated, but numeric infeasibility and optimality are not used as proofs. In 7C compare equal proof obligations and count boundary construction separately.

## B9. Complexity and non-applicability counterexamples

NP-hardness of a single query follows from set cover: distinct observations, one rule per input set, slot bound equal to cover size, and U the entire element universe. The explicitly supplied old-boundary repair decision problem is NP-complete: NP membership follows by guessing X and one preparation per explicit p; NP-hardness from weighted set cover by old maximum singletons (one old rule per singleton, one slot, constant observation), a new base with no rules and one available rule edit per input set. A patch covers all singleton obligations exactly when its selected sets cover the universe. Do not extend this NP membership claim to an implicit boundary with completeness as part of the task. Frontier sizes, old enumeration, negative proofs and master proof graphs can be exponential. The 24-edit interchangeable example demonstrates that enumeration of 2^24 masks is not mandatory for the implemented proof system; it says nothing about typical large instances or runtime advantage.

Monotonicity is essential. If A restores a missing rule but B removes it, {A} can succeed and {A,B} fail; an empty cut inferred from the full set would incorrectly exclude {A}. Conflict-dependent edits, added costs charged to preparation, support revocation and sequence-dependent transformations are outside this model unless recast with a new sound proof. Sequential faults cannot in general be collapsed to the union of single-fault alternatives (historical 5A counterexample remains in force). If preparation S is endogenous, the obstruction hypergraph computed for one arbitrary S need not constrain another S. If a new probe gives noisy or adversarial labels, a deterministic partition refinement is not automatically a valid abstraction. None of these assumptions is a claim about a real system.

## B10. Relationship to semantic refinement and prior methods

Let sem_rec(M) be the old attainable feasible union set. Then CAP detection is a projected semantic difference, and restoration is reverse inclusion. Define sem_bad(M)={star} union (L\sem_rec(M)), using a common sentinel star to keep the semantic domain nonempty. Preservation is exactly sem_bad(M_X) subseteq sem_bad(M0), a semantic refinement condition. Therefore the abstract objective fits the language of model-refinement repair (Kautz & Rumpe, 2018); this algebraic reduction does not show that every assumption or implementation of their general search applies to CAP. Similarly, individual feasibility as a function of applied edits fits Diffuse-style exhibiting/sufficient change relations (Maoz & Ringert, 2018) for witnesses restored relative to the base and full patched model. In the monotone class those two relations coincide for successful sets. Their generic relations, and generic monotone duality, are not CAP novelty.

The results establish that an exact recovery-family contract exposes a high-order regression invisible to all lower-order signatures; complementary information and preparation resources can change the optimal compensation cost by a provable order-dependent factor; a checked old frontier and anchored negative evidence enable minimum-cost architecture repair with independently checkable abstract-model guarantees. The comparative and native-recovery experiments are documented separately. These results do not establish absolute novelty; the comparison with Chen and Wei (2026) remains limited by full-text access.
