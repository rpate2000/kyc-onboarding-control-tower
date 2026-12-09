-- One row per case, as of the single UTC snapshot in settings. Calendar hours.
WITH history AS (
  SELECT e.*, lead(stage) OVER seq AS next_stage,
         lead(at_hour) OVER seq AS next_hour,
         row_number() OVER (PARTITION BY case_id ORDER BY seq DESC) AS recency
  FROM events e CROSS JOIN settings s WHERE e.at_hour <= s.cutoff_hour
  WINDOW seq AS (PARTITION BY case_id ORDER BY seq)
), rework AS (
  SELECT case_id, sum(stage = 'Awaiting documents') AS doc_requests,
         sum(CASE WHEN stage = 'Awaiting documents'
             THEN coalesce(next_hour, cutoff_hour) - at_hour ELSE 0 END) AS doc_wait_hours
  FROM history CROSS JOIN settings GROUP BY case_id
)
SELECT c.*, h.stage, h.at_hour AS stage_enter_hour,
       coalesce(h.reason,'') AS reason, r.doc_requests, r.doc_wait_hours,
       CASE WHEN h.stage IN ('Activated','Declined','Withdrawn') THEN h.at_hour END AS resolved_hour,
       CASE WHEN h.stage IN ('Activated','Declined','Withdrawn') THEN h.at_hour
            ELSE s.cutoff_hour END - c.received_hour AS elapsed_hours,
       s.cutoff_hour-h.at_hour AS stage_age_hours,
       CASE WHEN h.stage IN ('Activated','Declined','Withdrawn') THEN
            CASE WHEN h.at_hour-c.received_hour > c.sla_hours THEN 'Closed late' ELSE 'Closed on time' END
            WHEN s.cutoff_hour-c.received_hour > c.sla_hours THEN 'Overdue'
            WHEN c.sla_hours-(s.cutoff_hour-c.received_hour) <= 24 THEN 'Due within 24h'
            ELSE 'Within SLA' END AS sla_state
FROM cases c JOIN history h ON h.case_id=c.case_id AND h.recency=1
JOIN rework r ON r.case_id=c.case_id CROSS JOIN settings s
ORDER BY c.case_id;
