"""Finite synthetic models only; no self-modifying agent, network or external access."""
from itertools import combinations
from fractions import Fraction
from random import Random
import json
from pathlib import Path


def subsets(items):
    items = tuple(sorted(items))
    for k in range(len(items)+1):
        for group in combinations(items, k):
            yield frozenset(group)


def closure(survivors, rules):
    available = frozenset(survivors)
    while True:
        expanded = available | {head for body, head in rules if body <= available}
        if expanded == available:
            return expanded
        available = expanded


def is_trap(t, rules):
    return bool(t) and all(head not in t or bool(body & t) for body, head in rules)


def minimum_trap(vertices, rules):
    return next((t for t in subsets(vertices) if is_trap(t, rules)), None)


def minimum_bad_fault(vertices, rules):
    return next((f for f in subsets(vertices) if closure(vertices-f, rules) != vertices), None)


def recovery_by_search(survivors, vertices, rules):
    # Independent exhaustive enumeration of legal individual reconstruction actions.
    todo = [frozenset(survivors)]
    seen = set(todo)
    while todo:
        state = todo.pop()
        if state == vertices:
            return True
        for body, head in rules:
            if body <= state and head not in state:
                child = state | {head}
                if child not in seen:
                    seen.add(child)
                    todo.append(child)
    return False


def min_seed(vertices, rules, selectable):
    return next((s for s in subsets(selectable) if closure(s, rules) == vertices), None)


def min_cover(elements, sets):
    return next((s for s in subsets(range(len(sets))) if set().union(*(sets[i] for i in s)) >= elements), None)


def set_cover_model(elements, sets):
    e = frozenset('e'+str(i) for i in elements)
    s = frozenset('s'+str(i) for i in range(len(sets)))
    rules = [(frozenset({'s'+str(i)}), 'e'+str(j)) for i, ss in enumerate(sets) for j in ss]
    rules.extend((e, x) for x in sorted(s))
    return e|s, rules, s


def reachable(start, budget, edges):
    # Finite integer-budget state space; costs strictly positive in this pilot.
    todo = [(start,budget)]
    seen = set(todo)
    while todo:
        node, remaining = todo.pop()
        for source,target,cost in edges:
            if source == node and 0 < cost <= remaining:
                state = (target,remaining-cost)
                if state not in seen:
                    seen.add(state)
                    todo.append(state)
    return {node for node, _ in seen}


def run():
    rng = Random(20261130)
    v = frozenset('AB')
    rules = [(frozenset('A'),'B'),(frozenset('B'),'A')]
    assert minimum_trap(v,rules)==v
    assert closure(frozenset(),rules)==frozenset()
    v3=frozenset('ABC')
    r3=[(frozenset('A'),'B'),(frozenset('B'),'A'),(frozenset('C'),'A'),(frozenset('A'),'C')]
    assert minimum_trap(v3,r3)==v3
    checked_faults=0
    for _ in range(500):
        v=frozenset(range(rng.randint(1,6)))
        r=[]
        for _ in range(rng.randint(0,14)):
            body=frozenset(i for i in sorted(v) if rng.random()<.30)
            r.append((body,rng.choice(sorted(v))))
        t=minimum_trap(v,r)
        f=minimum_bad_fault(v,r)
        assert (None if t is None else len(t))==(None if f is None else len(f))
        for fault in subsets(v):
            expected=not any(is_trap(tt,r) for tt in subsets(fault))
            assert (closure(v-fault,r)==v)==expected==recovery_by_search(v-fault,v,r)
            checked_faults+=1
    for _ in range(200):
        e=set(range(rng.randint(1,5)))
        sets=[{j for j in sorted(e) if rng.random()<.5} for _ in range(rng.randint(1,6))]
        v,r,s=set_cover_model(e,sets)
        a,b=min_cover(e,sets),min_seed(v,r,s)
        assert (None if a is None else len(a))==(None if b is None else len(b))
    # Pure AND prerequisites create complementarity, contradicting submodularity.
    r=[(frozenset('AB'),'C')]
    n=lambda s:len(closure(frozenset(s),r))
    assert n('ABC')==3 and n('AB')-n('A')>n('B')-n('')
    # One-step greedy chooses F; E is less valuable today but preserves path to G.
    edges=[('S','F',1),('S','E',1),('E','G',1),('F','S',3)]
    scores={'S':0,'F':3,'E':2,'G':10}
    future={x:sorted(reachable(x,1,edges)) for x in ['F','E']}
    greedy=max(['F','E'],key=scores.get)
    optimal=max(reachable('S',2,edges),key=scores.get)
    assert greedy=='F' and optimal=='G' and 'G' not in future['F']
    # Tight single-hidden-defect bound for a uniform distinct-query sample.
    rates=[]
    for N in range(1,11):
        for q in range(N+1):
            samples=list(combinations(range(N),q))
            misses=sum(j not in x for j in range(N) for x in samples)
            rate=Fraction(misses,N*len(samples))
            assert rate==Fraction(N-q,N)
            rates.append((N,q,str(rate)))
    return dict(status='PASS',scope='synthetic finite model only',seed=20261130,
                hypergraphs=500,fault_scenarios=checked_faults,set_cover_instances=200,
                single_hidden_defect_exact_cases=len(rates),
                two_component_cycle_minimum_fatal_fault=2,
                three_component_mutual_repair_minimum_fatal_fault=3,
                non_submodularity_marginals={'empty_plus_B':n('B')-n(''),'A_plus_B':n('AB')-n('A')},
                evolution={'greedy_final_score':scores[greedy],'horizon_2_optimum_score':scores[optimal],
                           'reachable_under_remaining_budget_1':future},
                limitations=['monotone availability rules','no costs for closure test','synthetic finite examples','not validation of native software or a novel theorem'])

if __name__=='__main__':
    result=run()
    print(json.dumps(result,indent=2))
