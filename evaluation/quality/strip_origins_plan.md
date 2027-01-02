# Drawing strip origins

Select the complete emit call and inspect argument zero. The two strips
have equal contents and distinct identities. Ask only whether the operands
belong to the same strip at the selected site. This classroom exercise
isolates one prerequisite of CWE-469. No snippet is compiled or executed
and no pointer difference is evaluated.

Enumerate four rows with bit zero for nonzero x and bit one for nonzero y.
Track the strip name and an integer offset from zero through four inclusive.
Offset four denotes one past the last element. Compare the symbolic strip
names at each arrival and check the hand trace. One distinct-origin row
suffices for a positive label. Early exits contribute to neither count.

Check the full call span, comparison, reached count and separate count.
Keep opaque transformations unresolved and retain all unlabelled call
candidates. Both C and C++ start open. Each split per syntax contains
four positive, four negative and two unknown cases, totalling 40 sites.
