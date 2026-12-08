#!/usr/bin/env python3
"""Flag common non-sargable predicates in a SQL file.

Usage:
    python scripts/check_sargable.py query.sql [more.sql ...]
    cat query.sql | python scripts/check_sargable.py -

Exit codes:
    0  no findings
    1  findings reported
    2  usage or file error

Heuristic, regex-based checker. It catches the common patterns listed in
SKILL.md; it does not parse SQL or read schema, so it cannot replace an
actual execution plan. Silence an intentional finding by putting
`-- sargable-ignore` on the same line.
"""

import re
import sys

IGNORE_MARKER = "sargable-ignore"

COMPARISON = r"(?:=|<>|!=|<=|>=|<|>|\bLIKE\b|\bIN\b|\bBETWEEN\b)"

# Functions that, when wrapped around a column on the left of a comparison,
# prevent an index seek.
FUNCTIONS = {
    "YEAR", "MONTH", "DAY", "DATEPART", "DATENAME", "DATEDIFF", "DATEDIFF_BIG",
    "DATEADD", "EOMONTH", "CONVERT", "CAST", "TRY_CONVERT", "TRY_CAST",
    "ISNULL", "COALESCE", "NULLIF", "UPPER", "LOWER", "LTRIM", "RTRIM", "TRIM",
    "LEFT", "RIGHT", "SUBSTRING", "REPLACE", "LEN", "DATALENGTH", "REVERSE",
    "ABS", "FLOOR", "CEILING", "ROUND", "FORMAT", "CONCAT", "STR",
    "DATE_TRUNC", "DATE_FORMAT", "TO_CHAR", "EXTRACT",
}

# Words inside function arguments that are not column references.
NON_COLUMN_WORDS = FUNCTIONS | {
    "GETDATE", "GETUTCDATE", "SYSDATETIME", "SYSUTCDATETIME", "CURRENT_TIMESTAMP",
    "NOW", "AS", "NULL", "AND", "OR", "NOT",
    # date parts
    "YEAR", "YY", "YYYY", "QUARTER", "QQ", "Q", "MONTH", "MM", "M", "DAYOFYEAR",
    "DY", "Y", "DAY", "DD", "D", "WEEK", "WK", "WW", "WEEKDAY", "DW", "HOUR", "HH",
    "MINUTE", "MI", "N", "SECOND", "SS", "S", "MILLISECOND", "MS",
    # types
    "DATE", "DATETIME", "DATETIME2", "SMALLDATETIME", "TIME", "INT", "BIGINT",
    "SMALLINT", "TINYINT", "DECIMAL", "NUMERIC", "FLOAT", "REAL", "MONEY",
    "VARCHAR", "NVARCHAR", "CHAR", "NCHAR", "BIT", "MAX", "TEXT",
}


def blank_out(text, pattern, flags=0):
    """Replace matches with spaces, keeping newlines so offsets map to lines."""
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=flags)


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def match_paren(text, open_idx):
    """Return index of the ')' matching text[open_idx] == '(' or -1."""
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def has_column_reference(args):
    for word in re.findall(r"(?<![@\w.])[A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)?", args):
        if word.split(".")[-1].upper() not in NON_COLUMN_WORDS:
            return True
    return False


def check(sql):
    """Return a list of (line, rule, message)."""
    findings = []

    ignored = {
        n for n, line in enumerate(sql.splitlines(), start=1) if IGNORE_MARKER in line
    }

    no_comments = blank_out(sql, r"--[^\n]*")
    no_comments = blank_out(no_comments, r"/\*.*?\*/", re.S)
    # Code with string literal contents blanked, for structural checks.
    code = blank_out(no_comments, r"N?'(?:[^']|'')*'")

    def add(offset, rule, message):
        line = line_of(sql, offset)
        if line not in ignored:
            findings.append((line, rule, message))

    # 1 + scalar UDF: function(column ...) <comparison>
    for m in re.finditer(r"(?<![@\w.])((?:\w+\.)?\w+)\s*\(", code):
        name = m.group(1)
        bare = name.split(".")[-1].upper()
        is_udf = "." in name and name.split(".")[0].lower() in {"dbo"}
        if bare not in FUNCTIONS and not is_udf:
            continue
        close = match_paren(code, m.end() - 1)
        if close == -1:
            continue
        after = code[close + 1:close + 12]
        if not re.match(r"\s*" + COMPARISON, after, re.I):
            continue
        args = code[m.end():close]
        if is_udf or has_column_reference(args):
            add(m.start(), "function-on-column",
                f"{name}(...) wraps a column before a comparison; move the "
                "logic to the value side (see reference/patterns.md #1).")

    # 2 / 3: column arithmetic before a comparison
    for m in re.finditer(
        r"(?<![@\w.'])([A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)?)\s*[-+*/%]\s*"
        r"[@\w.]+\s*(?:=|<>|!=|<=|>=|<|>)(?!=)",
        code,
    ):
        if m.group(1).upper() in NON_COLUMN_WORDS:
            continue
        add(m.start(), "arithmetic-on-column",
            f"'{m.group(0).strip()}' computes on a column; move the arithmetic "
            "to the other side or use a computed column (patterns.md #2-#3).")

    # 4: optional parameter without RECOMPILE
    if not re.search(r"OPTION\s*\(\s*RECOMPILE\s*\)", code, re.I):
        for m in re.finditer(
            r"\bOR\s+@\w+\s+IS\s+NULL\b|@\w+\s+IS\s+NULL\s+OR\b", code, re.I
        ):
            add(m.start(), "optional-parameter",
                "'@p IS NULL OR col = @p' without OPTION (RECOMPILE); use "
                "RECOMPILE or parameterized dynamic SQL (patterns.md #4).")

    # 5: leading wildcard (needs string contents, so use no_comments)
    for m in re.finditer(r"\bLIKE\s+(?:N?'%|'%'\s*\+|N'%'\s*\+)", no_comments, re.I):
        add(m.start(), "leading-wildcard",
            "LIKE pattern starts with '%'; use a prefix search, a reversed "
            "computed column, or full-text search (patterns.md #5).")

    # 6: CASE expression on the column side
    for m in re.finditer(r"\bEND\s*(?:=|<>|!=|<=|>=|<|>)(?!=)", code, re.I):
        add(m.start(), "case-on-column",
            "CASE ... END is compared directly; split it into plain predicates "
            "(patterns.md #6).")

    # BETWEEN with date literals
    for m in re.finditer(r"\bBETWEEN\s+'\d{4}-?\d{2}-?\d{2}", no_comments, re.I):
        add(m.start(), "between-dates",
            "BETWEEN with dates; use 'col >= start AND col < next_start'.")

    # Possible implicit conversion: N'...' literal compared to a column
    for m in re.finditer(r"(?:=|<>|!=|\bIN\s*\()\s*N'", no_comments, re.I):
        add(m.start(), "possible-implicit-conversion",
            "N'...' literal: confirm the column is nvarchar, otherwise drop the "
            "N prefix (reference/implicit-conversion.md).")

    return sorted(set(findings))


def main(argv):
    if len(argv) < 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2

    total = 0
    for path in argv[1:]:
        try:
            if path == "-":
                sql = sys.stdin.read()
            else:
                with open(path, encoding="utf-8-sig") as f:
                    sql = f.read()
        except FileNotFoundError:
            print(f"error: file not found: {path}", file=sys.stderr)
            return 2
        except UnicodeDecodeError:
            print(f"error: {path} is not UTF-8 text; re-save it as UTF-8.",
                  file=sys.stderr)
            return 2

        for line, rule, message in check(sql):
            print(f"{path}:{line}: [{rule}] {message}")
            total += 1

    if total:
        print(f"\n{total} finding(s). Fix them and run again.")
        return 1
    print("OK: no non-sargable patterns found.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
