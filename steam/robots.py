"""robots.txt: our own matcher (the one from project 1, LDLC), with wildcards "*" and "$".

The rules:
    - a rule matches when the path STARTS with it; "*" = any characters, "$" at the end = the path ends there;
    - if several rules match, the LONGEST rule wins; Allow wins a tie;
    - no rule matches: allowed.
"""
import re
from urllib.parse import urlsplit


def rule_matches(rule, path):
    """True if one robots.txt rule matches a path ("/a?b=1")."""
    if not rule:
        return False
    anchored = rule.endswith("$")
    if anchored:
        rule = rule[:-1]
    pattern = ".*".join(re.escape(part) for part in rule.split("*"))
    if anchored:
        pattern += "$"
    return re.match(pattern, path) is not None


def rules_for_everyone(robots_text):
    """The rules of the "User-agent: *" groups, as a list of ("allow" | "disallow", rule)."""
    rules, agents, in_rules = [], [], False
    for line in robots_text.splitlines():
        line = line.split("#", 1)[0].strip()
        name, _, value = line.partition(":")
        name, value = name.strip().lower(), value.strip()
        if name == "user-agent":
            if in_rules:                       # a new group starts
                agents, in_rules = [], False
            agents.append(value)
        elif name in ("allow", "disallow"):
            in_rules = True
            if "*" in agents and value:
                rules.append((name, value))
    return rules


def allowed(robots_text, url):
    """True if robots.txt lets us download this URL (its path WITH the query string)."""
    parts = urlsplit(url)
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    best = None
    for kind, rule in rules_for_everyone(robots_text):
        if rule_matches(rule, path):
            key = (len(rule), kind == "allow")
            if best is None or key > best:
                best = key
    return best is None or best[1]
