"""readme_drift: a rule-based detector of README claims invalidated by code changes.

The detector reads the first-parent history of a repository's default branch,
extracts checkable claims from the root README, checks each claim statically
against the repository at every relevant commit, and records drift events with
the commit that broke the claim and the commit that fixed it.

Components (one module each)
    repository      access to the sampled repositories and their Git trees
    readme_history  the root README at every first-parent commit, following renames
    parser          Markdown sections, code blocks, links; shell commands
    claims          classification into the seven claim types; placeholders; scope
    checks          one static check per claim type
    evidence        the file that makes each claim true
    replay          re-checking claims at commits that change the README or evidence
    drift           drift events under the commit-attribution rule
    links           external links, requested twice one week apart
    filters         rules that suppress known false-warning patterns
    storage         writing results to the study database
    pipeline        the components above run in order on one repository
    judge, agent    LLM judges of a kept warning: one call (J1), agent with read-only tools (J2)
    repair          LLM repair of a confirmed warning, with the code change (R1) or without (R2)

The detector uses no LLM; the judges and the repair are separate experiments.

Claim types
    1 install and build commands   2 command-line usage   3 code names
    4 file and folder paths        5 version requirements  6 environment variables
    7 links
"""
__version__ = "1.2"

CLAIM_TYPES = {
    1: "install and build commands",
    2: "command-line usage",
    3: "code names",
    4: "file and folder paths",
    5: "version requirements",
    6: "environment variables",
    7: "links",
}
