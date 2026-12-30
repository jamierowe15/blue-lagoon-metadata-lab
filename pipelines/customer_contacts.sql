-- SPDX-License-Identifier: MIT
-- Joins orders from one system to accounts in another.
CREATE TABLE "kingston-payments"."customer_contacts" AS
SELECT a.account_id,
       a.last_name,
       o."customerEmail"      AS reach_at,
       md5(o."customerEmail") AS contact_key,
       o.total                AS last_order_total
FROM "kingston-payments"."accounts" AS a
JOIN "falmouth-orders"."orders" AS o ON o.order_id = a.account_id
