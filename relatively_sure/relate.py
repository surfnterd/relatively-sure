"""How two people are related, in everyday English."""
from collections import deque


def _up(fam, pid):
    """Every ancestor of pid, with the number of steps and the step below it."""
    found, queue = {pid: (0, None)}, deque([pid])
    while queue:
        here = queue.popleft()
        for parent in fam.people[here].parents:
            if parent in fam.people and parent not in found:
                found[parent] = (found[here][0] + 1, here)
                queue.append(parent)
    return found


def _down(found, top):
    path = [top]
    while found[path[-1]][1]:
        path.append(found[path[-1]][1])
    return path


def _word(sex, m, f, either):
    return m if sex == "m" else f if sex == "f" else either


def _greats(n):
    return "great-" * n


def _ordinal(n):
    names = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
    return names[n - 1] if n <= len(names) else f"{n}th"


def _blood(person, up_a, up_h, half):
    s = person.sex
    if up_a == 0:
        if up_h == 1:
            return _word(s, "father", "mother", "parent")
        return _greats(up_h - 2) + _word(s, "grandfather", "grandmother", "grandparent")
    if up_h == 0:
        if up_a == 1:
            return _word(s, "son", "daughter", "child")
        return _greats(up_a - 2) + _word(s, "grandson", "granddaughter", "grandchild")
    if up_a == 1 and up_h == 1:
        return half + _word(s, "brother", "sister", "sibling")
    if up_a == 1:
        return half + _greats(up_h - 2) + _word(s, "uncle", "aunt", "aunt or uncle")
    if up_h == 1:
        return _greats(up_a - 2) + _word(s, "nephew", "niece", "niece or nephew")
    removed = abs(up_a - up_h)
    times = {0: "", 1: " once removed", 2: " twice removed"}.get(removed, f" {removed} times removed")
    return f"{half}{_ordinal(min(up_a, up_h) - 1)} cousin{times}"


def blood(fam, pid, home):
    """(words, path from pid to home) for people who share an ancestor, or None."""
    if pid == home:
        return "", [pid]
    a, h = _up(fam, pid), _up(fam, home)
    shared = [x for x in a if x in h]
    if not shared:
        return None
    top = min(shared, key=lambda x: (a[x][0] + h[x][0], x))
    up_a, up_h = a[top][0], h[top][0]
    nearest = [x for x in shared if a[x][0] == up_a and h[x][0] == up_h]
    half = ""
    if up_a and up_h and len(nearest) == 1:
        # only call it half when both second parents are known, and differ
        kids = [fam.people[_down(a, top)[1]], fam.people[_down(h, top)[1]]]
        others = [[p for p in k.parents if p != top] for k in kids]
        if all(others) and others[0] != others[1]:
            half = "half-"
    up_path = _down(a, top)[::-1]
    return _blood(fam.people[pid], up_a, up_h, half), up_path + _down(h, top)[1:]


def describe(fam, pid, home):
    """(words, path). Words are '' for the home person and None when no link is known."""
    if home not in fam.people:
        return None, []
    found = blood(fam, pid, home)
    if found:
        return found
    for partner in fam.partners(pid):
        near = blood(fam, partner.id, home)
        if near:
            words, path = near
            role = "partner"
            if fam.were_married(pid, partner.id):
                role = _word(fam.people[pid].sex, "husband", "wife", "partner")
                order = [q for q in partner.married if q in fam.people]
                if len(order) > 1 and pid in order[:5] and role != "partner":   # "married: [first, second]" is in order
                    role = ("first", "second", "third", "fourth", "fifth")[order.index(pid)] + " " + role
            if not words:
                return role, [pid] + path
            return f"{words}'s {role}", [pid] + path
    return None, []
