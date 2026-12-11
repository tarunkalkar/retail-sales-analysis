-- Lines set aside by the daily checks, by reason. A line can break more than one rule.
SELECT reason, COUNT(*) AS lines
FROM (SELECT unnest(reasons) AS reason FROM rejects)
GROUP BY reason ORDER BY lines DESC, reason;
