WITH labels AS (
    SELECT '组1' AS a, '栏1' AS b
    UNION ALL
    SELECT '组1' AS a, '栏2' AS b
    UNION ALL
    SELECT '组2' AS a, '栏1' AS b
    UNION ALL
    SELECT '组2' AS a, '栏2' AS b
)
SELECT a || b FROM labels;
