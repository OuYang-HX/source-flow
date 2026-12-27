SELECT '今日' || '简报' AS title;
SELECT CASE WHEN compact THEN '小窗' ELSE '全屏' END AS title FROM settings;
SELECT display_name AS title FROM settings;
