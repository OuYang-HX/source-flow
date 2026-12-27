WITH labels AS (SELECT '今日' AS prefix)
SELECT prefix || '简报' AS title FROM labels;

WITH labels AS (SELECT '小窗' AS tab UNION ALL SELECT '全屏')
SELECT tab AS title FROM labels;

SELECT display_name AS title FROM settings;
