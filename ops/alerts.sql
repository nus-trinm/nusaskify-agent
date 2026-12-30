-- Two alert checks. A query returns rows only if its alert fires.
-- Run them with `make alerts`, for example every 5 minutes. :now is the current time in UTC.

-- alert: A passage of another tenant was returned or sent to the model in the last 24 hours. Threshold: 1.
WITH used AS (
  SELECT 'run' AS source, r.id AS request, r.tenant_id, r.created_at, s.chunk_ids AS ids
  FROM agent_runs r JOIN trace_steps s ON s.run_id = r.id
  UNION ALL
  SELECT 'run', id, tenant_id, created_at, source_chunk_ids FROM agent_runs
  UNION ALL
  SELECT 'query', id, tenant_id, created_at, retrieved_chunk_ids FROM query_logs
)
SELECT DISTINCT used.source, used.request, used.created_at, used.tenant_id AS request_tenant,
       chunk.id AS passage_id, document.tenant_id AS passage_tenant
FROM used
JOIN json_each(used.ids) AS item
JOIN chunks AS chunk ON chunk.id = item.value
JOIN documents AS document ON document.id = chunk.document_id
WHERE document.tenant_id <> used.tenant_id
  AND datetime(used.created_at) > datetime(:now, '-24 hours')
  -- SQLite can reuse the ID of a deleted passage, so ignore documents uploaded after the request.
  AND document.created_at <= used.created_at
ORDER BY used.created_at;

-- alert: The model cost of the last hour is more than 2x the usual, or cannot be judged. Threshold: 2.
WITH calls AS (
  SELECT datetime(r.created_at) AS at, s.cost, s.input_tokens IS NOT NULL AND s.cost IS NULL AS unpriced
  FROM trace_steps s JOIN agent_runs r ON r.id = s.run_id
  WHERE s.type = 'model'
),
last_hour AS (
  SELECT sum(cost) AS cost, coalesce(sum(unpriced), 0) AS unpriced
  FROM calls WHERE at > datetime(:now, '-1 hour')
),
earlier_hours AS (
  -- Hours with an unknown cost are left out; counting them as zero would lower the usual cost.
  SELECT sum(cost) AS cost
  FROM calls WHERE at <= datetime(:now, '-1 hour') AND at > datetime(:now, '-7 days', '-1 hour')
  GROUP BY CAST((julianday(:now) - julianday(at)) * 24 AS INTEGER)
  HAVING sum(unpriced) = 0 AND sum(cost) IS NOT NULL
),
usual AS (
  -- Only hours with model calls. With quiet hours included, every normal morning would fire.
  SELECT avg(cost) AS cost, count(*) AS hours FROM earlier_hours
)
SELECT CASE WHEN last_hour.unpriced THEN 'cannot be judged: LLM_PRICE_* is not set' ELSE 'cost jump' END AS problem,
       round(last_hour.cost, 6) AS last_hour_usd, round(usual.cost, 6) AS usual_usd, usual.hours AS usual_hours
FROM last_hour, usual
WHERE last_hour.unpriced OR (usual.hours >= 3 AND last_hour.cost > 2 * usual.cost);
