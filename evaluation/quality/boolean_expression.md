# Local Boolean expressions

The query describes the selected first return expression or first if condition
at function entry. Rust also accepts a single implicit Boolean tail expression. It assumes well-formed source, ordinary primitive Boolean
arguments, and the supplied syntax tree as written. For Python and ECMAScript,
annotations do not enforce the primitive argument assumption. The query makes
no claims about callers, branch effects, path feasibility or actual runtime values.

Use a top-level named function or a static method in a top-level Java class.
Select the whole expression with or without enclosing parentheses. Supply all
1–16 argument names in order, including unused ones. Names are distinct ASCII
identifiers up to 128 characters. Only direct value parameters qualify. Go may
group parameters. TypeScript and Python may omit annotations. Direct returns
require a Boolean result where annotated. First conditions also admit ordinary
procedures, including Java/C/C++ void and int results. Writes and declarations
that could obscure input bindings can cause rejection anywhere in the body.

Operators include logical negation, short-circuit conjunction and disjunction,
and Boolean equality and inequality, including strict ECMAScript comparisons.
C logical results are canonical zero or one. C uses the existing snapshot
checks for C23 spellings and also accepts _Bool. Comments and decorations can
make syntax fall outside the accepted shapes.

Each function is limited to 32 KiB and 4096 syntax nodes. Parsing the selected
expression visits at most 512 nodes with depth at most 64 from a zero-based
root. Go, Rust, C and C++ additionally inspect only a bounded source file
(64 KiB, 32768 nodes), limited to functions, comments and a Go package clause
where applicable. C and C++ reject possible preprocessing. The caller must
exclude external macros, generated substitutions and cross-file shadowing of
primitive names, including declarations in other Go package files. No package
index, callee analysis, compilation or execution participates in extraction.
