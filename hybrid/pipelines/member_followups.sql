-- SPDX-License-Identifier: MIT
-- Joins a file kept in Azure to a table kept on site. The result stays on site.
CREATE TABLE "portland-branch"."member_followups" AS
SELECT m.member_id,
       md5(o.customer_email) AS follow_key,
       o.total               AS last_order_total
FROM "portland-branch"."members" AS m
JOIN "negril-exports"."orders" AS o ON CAST(o.order_id AS integer) = m.member_id
