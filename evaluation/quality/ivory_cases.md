# Ivory drawing exercises

Each file declares an automatically generated drawing entry and a local runtime
support method. For every ordinary input row, all calls return normally.
The question is whether each row reaches the designated support method at
least once. Multiple calls in one row count once. Compilation and deployment
are outside the question.

The first positional argument corresponds to the least significant bit of a
zero-based row number. A set bit means true. The sorted positive rows give
all, some or none of the possible inputs. Protection exercises deliberately
reach an unresolved call, recursion or a loop and require unknown with null
rows. Each language shares its family's partition and answer. Ranges cover
whole declarations in half-open UTF-8 byte offsets, excluding leading
indentation and the final newline.

The registration hashes preserve list order. Each SHA-256 covers UTF-8 JSON
with sorted keys, compact separators, unescaped Unicode and one trailing LF.
Cases include all fields. Inputs omit rows and expected. Labels retain id,
rows and expected. The tests check metadata and independent Boolean answers
without running any exercise.
