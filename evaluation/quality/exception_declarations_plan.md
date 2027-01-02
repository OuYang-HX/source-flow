# Drawing exception declarations

The catch question (CWE-396) selects the complete Java catch or Python
except clause. The throws question (CWE-397) selects only the Java throws
node. The two Java rules have separate identifiers and each input carries
one designated rule and byte range. Retain any other candidates.

General Java types are Exception and Throwable in java.lang. Python uses
Exception and BaseException, with a bare except counted as general. A known
list or tuple is general when any member is general. Unconfirmed names and
shadowed bindings stay unresolved. These exercises cover declaration breadth
only, without inferring what the drawing operation throws.

Each of three model-language cells has two splits of four general, four
narrow and two unresolved declarations. The 60 sources are distinct.
All prior cells are pair. Check the exact span, requested property, Boolean
generality and comparison for solved answers.
