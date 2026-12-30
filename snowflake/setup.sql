-- Run once in Snowflake as ACCOUNTADMIN. Creates a separate login for this project that can
-- use only its own database and one small warehouse. Replace <PUBLIC_KEY> first.
use role accountadmin;

-- Smallest size, and it turns off after a minute without work.
create warehouse if not exists ingredient_wh
  warehouse_size = xsmall auto_suspend = 60 auto_resume = true
  initially_suspended = true statement_timeout_in_seconds = 900;

-- Stops this warehouse if it ever uses 20 credits in a month.
create resource monitor if not exists ingredient_monitor
  with credit_quota = 20 frequency = monthly start_timestamp = immediately
  triggers on 90 percent do suspend on 100 percent do suspend_immediate;
alter warehouse ingredient_wh set resource_monitor = ingredient_monitor;

create database if not exists ingredient_tracker;

create role if not exists ingredient_role;
grant usage, operate on warehouse ingredient_wh to role ingredient_role;
grant usage, create schema on database ingredient_tracker to role ingredient_role;
grant role ingredient_role to role sysadmin;  -- so you can see the tables too

-- A service user signs in with a key only. It has no password.
create user if not exists ingredient_loader
  type = service default_role = ingredient_role default_warehouse = ingredient_wh;
alter user ingredient_loader set rsa_public_key = '<PUBLIC_KEY>';
grant role ingredient_role to user ingredient_loader;

-- Your account identifier, and proof that the user exists.
select current_organization_name() || '-' || current_account_name() as account_identifier,
       current_region() as region;
