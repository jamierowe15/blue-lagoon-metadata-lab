-- SPDX-License-Identifier: MIT
-- Built from customer_contacts, so it is two steps away from the orders.
CREATE TABLE "kingston-payments"."campaign_audience" AS
WITH latest AS (
  SELECT contact_key, last_name, last_order_total
  FROM "kingston-payments"."customer_contacts"
)
SELECT contact_key           AS audience_key,
       'Hi ' || last_name    AS greeting,
       SUM(last_order_total) AS spend
FROM latest
GROUP BY contact_key, last_name
