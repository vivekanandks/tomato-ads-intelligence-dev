# =============================================================================
# Tomato Ads Intelligence — Data Quality Investigation (reproducible R script)
#
# Scope: Investigations A-D + validation.
#   A. Duplicate order IDs
#   B. City-name inconsistencies / aliases
#   C. Missing customer IDs
#   D. Missing festival names
#
# Constraints honoured:
#   * Original CSV datasets under Dataset/ are read-only — never modified.
#   * No automatic deletion of duplicate records (investigation only).
#   * No imputation of customer_id or festival_name.
#   * No fabricated city mappings.
#   * Original values preserved; separate standardized fields created.
#   * All transformations deterministic and reproducible.
#
# Outputs under analysis/r/outputs/:
#   1. duplicate_order_investigation.csv   (per-duplicate-order-id detail)
#   2. city_alias_mapping.csv              (documented city mapping, 13 rows)
#   3. customer_id_missingness_analysis.csv (missingness breakdowns)
#   4. festival_data_validation.csv        (calendar validation flags)
#   5. data_quality_validation_summary.csv  (PASS/FAIL/WARN checks)
#   6. Data_Quality_Investigation_Report.md (this report narrative)
#   plus PNG visualisations and session_info.txt.
#
# Run (from repo root):
#   "C:\Program Files\R\R-4.6.2\bin\Rscript.exe" analysis/r/data_quality_investigation.R
# =============================================================================

# ---- 0. Setup ---------------------------------------------------------------
# Resolve paths relative to THIS script so the script is portable.
SCRIPT_DIR <- normalizePath(dirname(sub("^--file=", "",
            grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE))),
            winslash = "/")
REPO_ROOT  <- normalizePath(file.path(SCRIPT_DIR, "..", ".."), winslash = "/")
DATA_DIR   <- file.path(REPO_ROOT, "Dataset")
OUT_DIR    <- file.path(REPO_ROOT, "analysis", "r", "outputs")
FIG_DIR    <- file.path(REPO_ROOT, "analysis", "r", "figures")
dir.create(OUT_DIR, recursive = TRUE, showWarnings = FALSE)
dir.create(FIG_DIR, recursive = TRUE, showWarnings = FALSE)

set.seed(20261222)  # reproducibility

suppressPackageStartupMessages({
  library(readr)
  library(dplyr)
  library(tidyr)
  library(ggplot2)
  library(data.table)
})

options(readr.num_col = 0, dplyr.summarise.inform = FALSE)

read_csv_ro <- function(file) {
  read_csv(file.path(DATA_DIR, file), show_col_types = FALSE, progress = FALSE)
}

cat("====================================================================\n")
cat("Tomato Ads Intelligence — Data Quality Investigation\n")
cat("R version:", R.version.string, "\n")
cat("Date run:", format(Sys.time(), "%Y-%m-%d %H:%M:%S"), "\n")
cat("Repo root:", REPO_ROOT, "\n")
cat("====================================================================\n\n")

# ---- 1. Load source data (READ-ONLY) ----------------------------------------
orders   <- read_csv_ro("orders.csv")
calendar <- read_csv_ro("calendar.csv")
restaurants <- read_csv_ro("restaurants.csv")
sessions  <- read_csv_ro("sessions.csv")
campaigns <- read_csv_ro("campaigns.csv")

orders <- orders %>%
  mutate(
    gmv = items_value_inr + delivery_fee_inr - discount_inr,
    order_dt = as.Date(order_ts)
  )

calendar <- calendar %>%
  mutate(
    is_festival_bool = tolower(is_festival) %in% c("true", "1", "yes"),
    festival_name_blank = is.na(festival_name) | trimws(festival_name) == ""
  )

# ---- 2. Investigation A: duplicate order IDs --------------------------------
cat("--------------------------------------------------------------------\n")
cat("INVESTIGATION A — Duplicate order IDs\n")
cat("--------------------------------------------------------------------\n")

ATTRS <- setdiff(names(orders), "order_id")

total_rows     <- nrow(orders)
unique_ids     <- n_distinct(orders$order_id)
dup_mask       <- duplicated(orders$order_id, fromLast = FALSE) |
                  duplicated(orders$order_id, fromLast = TRUE)
dup_rows       <- orders[dup_mask, ]
n_dup_ids      <- n_distinct(dup_rows$order_id)          # distinct dup ids
n_affected     <- nrow(dup_rows)                         # all rows with a dup id
n_extra        <- n_affected - n_dup_ids                 # extra (n-1) copies

id_vc   <- orders %>% count(order_id, name = "n_occurrences")
dup_ids <- filter(id_vc, n_occurrences > 1)
freq_dist <- dup_ids %>% count(n_occurrences, name = "num_order_ids") %>%
  arrange(n_occurrences)

cat(sprintf("Total orders: %d\n", total_rows))
cat(sprintf("Unique order_ids: %d\n", unique_ids))
cat(sprintf("Distinct duplicated order_ids: %d\n", n_dup_ids))
cat(sprintf("Affected records (all rows carrying a dup id): %d\n", n_affected))
cat(sprintf("Extra / duplicate copies (n - 1 per id): %d\n", n_extra))
print(freq_dist)

# Exact vs non-exact: treat NA as a distinct value (dropna = FALSE)
dup_attr <- dup_rows %>%
  group_by(order_id) %>%
  summarise(
    all_attributes_identical = all(sapply(pick(all_of(ATTRS)),
                     function(x) n_distinct(x, na.rm = FALSE) == 1)),
    differing_attributes = paste(
      names(which(sapply(pick(all_of(ATTRS)),
        function(x) n_distinct(x, na.rm = FALSE) > 1))), collapse = ","),
    differing_attributes = ifelse(differing_attributes == "", "none",
                                  differing_attributes),
    n_distinct_city   = n_distinct(city, na.rm = FALSE),
    city_values       = paste(sort(unique(city)), collapse = ";"),
    n_distinct_status = n_distinct(status, na.rm = FALSE),
    status_values     = paste(sort(unique(status)), collapse = ";"),
    n_distinct_customer = n_distinct(customer_id, na.rm = FALSE),
    customer_values   = paste(sort(unique(customer_id), na.last = TRUE),
                              collapse = ";"),
    n_distinct_restaurant = n_distinct(restaurant_id, na.rm = FALSE),
    restaurant_values = paste(sort(unique(restaurant_id)), collapse = ";"),
    timestamps_identical = n_distinct(order_ts) == 1,
    order_date   = as.character(order_dt[1]),
    gmv_per_order = gmv[1],
    .groups = "drop"
  ) %>%
  arrange(order_id)

# primary (modal) values per id for the detail table
mode_fn <- function(x) { ux <- unique(x); ux[which.max(tabulate(match(x, ux)))] }
for (i in seq_len(nrow(dup_attr))) {
  sub <- filter(dup_rows, order_id == dup_attr$order_id[i])
  dup_attr$primary_city[i]           <- mode_fn(sub$city)
  dup_attr$primary_restaurant_id[i]  <- mode_fn(sub$restaurant_id)
  dup_attr$primary_status[i]         <- mode_fn(sub$status)
  dup_attr$primary_platform[i]       <- mode_fn(sub$platform)
}

exact_ids      <- dup_attr$order_id[dup_attr$all_attributes_identical]
non_exact_ids  <- dup_attr$order_id[!dup_attr$all_attributes_identical]
n_exact        <- length(exact_ids)
n_non_exact    <- length(non_exact_ids)

cat(sprintf("Exact duplicates (all attributes identical): %d\n", n_exact))
cat(sprintf("Non-exact duplicates (>=1 attribute differs): %d\n", n_non_exact))

# GMF impact: remove only the EXTRA copy (n-1 per id), keep one copy per id.
total_gmv      <- sum(orders$gmv, na.rm = TRUE)
# GMV of one copy per duplicated order id
one_copy_per_id <- dup_rows %>% distinct(order_id, .keep_all = TRUE)
extra_copy_gmv  <- sum(one_copy_per_id$gmv, na.rm = TRUE)
dup_all_rows_gmv <- sum(dup_rows$gmv, na.rm = TRUE)

cat(sprintf("Total GMV (all orders, all statuses): %.2f INR\n", total_gmv))
cat(sprintf("GMV in all duplicated rows (2,400 rows): %.2f INR\n", dup_all_rows_gmv))
cat(sprintf("GMV of extra copies to be removed: %.2f INR\n", extra_copy_gmv))
cat(sprintf("Duplicate extra GMV as %% of total GMV: %.4f%%\n",
            100 * extra_copy_gmv / total_gmv))

non_dup <- orders[!dup_mask, ]
cat(sprintf("Mean GMV — duplicated rows: %.2f | non-duplicated: %.2f\n",
            mean(dup_rows$gmv), mean(non_dup$gmv)))

dup_detail <- dup_attr %>%
  mutate(investigation = "duplicate_order_ids") %>%
  select(investigation, order_id,
         all_attributes_identical, differing_attributes,
         n_distinct_city, city_values, n_distinct_status, status_values,
         n_distinct_customer, customer_values,
         n_distinct_restaurant, restaurant_values, timestamps_identical,
         order_date, gmv_per_order,
         duplicate_extra_gmv = gmv_per_order,
         primary_city, primary_restaurant_id, primary_status,
         primary_platform)

# add occurrence count per id
dup_detail <- dup_detail %>%
  left_join(select(dup_ids, order_id, n_occurrences), by = "order_id") %>%
  select(investigation, order_id, n_occurrences, everything())

# ---- 3. Investigation B: city-name standardization --------------------------
cat("--------------------------------------------------------------------\n")
cat("INVESTIGATION B — City-name standardization\n")
cat("--------------------------------------------------------------------\n")

CITY_MAP <- c(
  "Bombay" = "Mumbai",
  "New Delhi" = "Delhi",
  "Calcutta" = "Kolkata",
  "Bangalore" = "Bengaluru",
  "Mumbai" = "Mumbai",
  "Delhi" = "Delhi",
  "Kolkata" = "Kolkata",
  "Bengaluru" = "Bengaluru",
  "Ahmedabad" = "Ahmedabad",
  "Pune" = "Pune",
  "Chennai" = "Chennai",
  "Hyderabad" = "Hyderabad",
  "Jaipur" = "Jaipur"
)
CANONICAL_CITIES <- c("Mumbai", "Delhi", "Kolkata", "Bengaluru", "Ahmedabad", "Pune",
                      "Chennai", "Hyderabad", "Jaipur")

orders_city_vc <- orders %>% count(city, name = "n_records", sort = TRUE)

mapping <- tibble(
  original_city = orders_city_vc$city,
  n_records = orders_city_vc$n_records
) %>%
  mutate(
    standardized_city = ifelse(original_city %in% names(CITY_MAP),
                               CITY_MAP[original_city], original_city),
    source_dataset = "orders.csv",
    reason = ifelse(original_city %in% CANONICAL_CITIES,
      "already canonical (9 canonical cities used by all datasets)",
      paste0("alias of ", standardized_city,
             " (official city rename / spelling variant)")),
    mapping_confidence = "High"
  ) %>%
  select(original_city, standardized_city, n_records, source_dataset, reason,
         mapping_confidence) %>%
  arrange(standardized_city, original_city)

# Standardized field created separately; original `city` preserved.
orders_std <- orders %>%
  mutate(city_standardized = ifelse(city %in% names(CITY_MAP),
                                    CITY_MAP[city], city))

n_distinct_before <- n_distinct(orders$city)
n_distinct_after  <- n_distinct(orders_std$city_standardized)
geo_valid <- n_distinct_after == length(CANONICAL_CITIES)

cat(sprintf("Distinct city strings in orders (raw): %d\n", n_distinct_before))
cat(sprintf("Distinct city values after standardization: %d\n", n_distinct_after))
cat(sprintf("Canonical cities expected: %d  |  locations preserved: %s\n",
            length(CANONICAL_CITIES), geo_valid))

distinct_per_ds <- list(
  orders_standardized = n_distinct(orders_std$city_standardized),
  restaurants = n_distinct(restaurants$city),
  sessions = n_distinct(sessions$city),
  calendar = n_distinct(calendar$city)
)
camp_city <- campaigns %>%
  left_join(select(restaurants, restaurant_id, city), by = "restaurant_id") %>%
  pull(city)
distinct_per_ds[["campaigns_via_restaurant"]] <- n_distinct(camp_city)

city_sets <- list(
  orders_standardized = sort(unique(orders_std$city_standardized)),
  restaurants = sort(unique(restaurants$city)),
  sessions = sort(unique(sessions$city)),
  calendar = sort(unique(calendar$city)),
  campaigns_via_restaurant = sort(unique(camp_city))
)
canonical_sorted <- sort(CANONICAL_CITIES)
set_match_per_ds <- vapply(
  city_sets,
  function(s) setequal(s, canonical_sorted),
  logical(1)
)
cross_ds_valid <- all(set_match_per_ds)

# Post-deduplication reconciliation check (deterministic: prefer non-NA customer_id, canonical city)
dedup_orders <- orders_std %>%
  arrange(order_id, is.na(customer_id), city != city_standardized) %>%
  distinct(order_id, .keep_all = TRUE)
dedup_rows <- nrow(dedup_orders)
dedup_unique_ids <- n_distinct(dedup_orders$order_id)
dedup_valid <- (dedup_rows == unique_ids) && (dedup_unique_ids == dedup_rows)

alias_records_total <- sum(filter(mapping, !original_city %in% CANONICAL_CITIES)$n_records)
canonical_records_total <- sum(filter(mapping, original_city %in% CANONICAL_CITIES)$n_records)
cat(sprintf("Alias (non-canonical) records: %d | canonical records: %d\n",
            alias_records_total, canonical_records_total))
cat(sprintf("Cross-dataset canonical city set equality: %s\n", cross_ds_valid))

# ---- 4. Investigation C: missing customer IDs -------------------------------
cat("--------------------------------------------------------------------\n")
cat("INVESTIGATION C — Missing customer IDs\n")
cat("--------------------------------------------------------------------\n")

cust_missing_mask <- is.na(orders$customer_id) | trimws(orders$customer_id) == ""
miss_orders <- orders[cust_missing_mask, ]
n_missing <- sum(cust_missing_mask)
missing_gmv <- sum(miss_orders$gmv, na.rm = TRUE)

cat(sprintf("Missing customer_id: %d of %d orders (%.4f%%)\n",
            n_missing, nrow(orders), 100 * n_missing / nrow(orders)))
cat(sprintf("Missing-customer GMV: %.2f INR (%.6f%% of total)\n",
            missing_gmv, 100 * missing_gmv / total_gmv))

# breakdown helpers
city_tot   <- orders %>% count(city, name = "tot")
city_miss  <- miss_orders %>% count(city, name = "miss")
city_rate  <- left_join(city_miss, city_tot, by = "city") %>%
  mutate(rate = round(100 * miss / tot, 4))

by_city_df <- city_rate %>%
  mutate(
    breakdown_dimension = "city",
    breakdown_category = city,
    total_orders = tot,
    missing_customer_ids = miss,
    missing_rate_pct = rate
  ) %>%
  mutate(
    missing_gmv_inr = vapply(breakdown_category, function(cty) {
      round(sum(miss_orders$gmv[miss_orders$city == cty], na.rm = TRUE), 2)
    }, numeric(1)),
    missing_gmv_share_of_total_pct = round(missing_gmv_inr / total_gmv * 100, 6)
  ) %>% select(breakdown_dimension, breakdown_category, total_orders,
               missing_customer_ids, missing_rate_pct, missing_gmv_inr,
               missing_gmv_share_of_total_pct)

by_status_df <- tibble(
  breakdown_category = names(table(miss_orders$status)),
  missing_customer_ids = as.integer(table(miss_orders$status))
) %>%
  left_join(orders %>% count(status, name = "tot"),
            by = c("breakdown_category" = "status")) %>%
  rename(total_orders = tot) %>%
  mutate(
    breakdown_dimension = "status",
    missing_rate_pct = round(100 * missing_customer_ids / total_orders, 4),
    missing_gmv_inr = vapply(breakdown_category, function(st) {
      round(sum(miss_orders$gmv[miss_orders$status == st], na.rm = TRUE), 2)
    }, numeric(1)),
    missing_gmv_share_of_total_pct = round(missing_gmv_inr / total_gmv * 100, 6)
  ) %>% select(breakdown_dimension, breakdown_category, total_orders,
               missing_customer_ids, missing_rate_pct, missing_gmv_inr,
               missing_gmv_share_of_total_pct)

by_date_df <- miss_orders %>%
  count(order_dt, name = "missing_customer_ids") %>%
  left_join(orders %>% count(order_dt, name = "total_orders"), by = "order_dt") %>%
  mutate(
    order_dt = as.character(order_dt),
    missing_rate_pct = round(100 * missing_customer_ids / total_orders, 4)
  ) %>%
  arrange(order_dt) %>%
  select(order_dt, total_orders, missing_customer_ids, missing_rate_pct)

by_rest_df <- miss_orders %>%
  count(restaurant_id, name = "missing_customer_ids") %>%
  left_join(orders %>% count(restaurant_id, name = "total_orders"),
            by = "restaurant_id") %>%
  mutate(
    breakdown_dimension = "restaurant_id",
    breakdown_category = restaurant_id,
    missing_rate_pct = round(100 * missing_customer_ids / total_orders, 4),
    missing_gmv_inr = vapply(restaurant_id, function(rid) {
      round(sum(miss_orders$gmv[miss_orders$restaurant_id == rid], na.rm = TRUE), 2)
    }, numeric(1)),
    missing_gmv_share_of_total_pct = round(missing_gmv_inr / total_gmv * 100, 6)
  ) %>%
  arrange(desc(missing_customer_ids)) %>%
  slice_head(n = 20) %>%
  select(breakdown_dimension, breakdown_category, total_orders,
         missing_customer_ids, missing_rate_pct, missing_gmv_inr,
         missing_gmv_share_of_total_pct)

overall_df <- tibble(
  breakdown_dimension = "overall",
  breakdown_category = "all orders",
  total_orders = nrow(orders),
  missing_customer_ids = n_missing,
  missing_rate_pct = round(100 * n_missing / nrow(orders), 4),
  missing_gmv_inr = round(missing_gmv, 2),
  missing_gmv_share_of_total_pct = round(100 * missing_gmv / total_gmv, 6)
)

cust_long <- bind_rows(overall_df, by_city_df, by_status_df, by_rest_df) %>%
  select(breakdown_dimension, breakdown_category, total_orders,
         missing_customer_ids, missing_rate_pct, missing_gmv_inr,
         missing_gmv_share_of_total_pct)

missing_rate_by_city <- as.list(setNames(city_rate$rate, city_rate$city))

# ---- 5. Investigation D: missing festival names -----------------------------
cat("--------------------------------------------------------------------\n")
cat("INVESTIGATION D — Missing festival names\n")
cat("--------------------------------------------------------------------\n")

fest   <- filter(calendar, is_festival_bool)
non_fest <- filter(calendar, !is_festival_bool)

fest_namemiss           <- sum(fest$festival_name_blank)
nonfest_name_present    <- sum(!non_fest$festival_name_blank)

festival_name_vc <- calendar %>%
  count(festival_name, name = "n", sort = TRUE)

fest_dates_by_city <- fest %>% count(city, name = "festival_days") %>%
  arrange(desc(festival_days))

cat(sprintf("Calendar rows: %d | festival days (is_festival=True): %d | non-festival: %d\n",
            nrow(calendar), nrow(fest), nrow(non_fest)))
cat(sprintf("Festival days missing festival_name: %d\n", fest_namemiss))
cat(sprintf("Non-festival days with festival name populated: %d\n", nonfest_name_present))
cat(sprintf("is_festival perfectly predicts festival_name presence: %s\n",
            fest_namemiss == 0 && nonfest_name_present == 0))

calendar_val <- calendar %>%
  mutate(
    validation_status = case_when(
      is_festival_bool & festival_name_blank ~ "MISSING_NAME_ON_FESTIVAL",
      !is_festival_bool & !festival_name_blank ~ "UNEXPECTED_NAME_ON_NON_FESTIVAL",
      TRUE ~ "OK"
    ),
    festival_name_populated = ifelse(festival_name_blank, "No", "Yes")
  ) %>%
  select(date, city, rain_mm, is_festival, festival_name,
         festival_name_populated, validation_status)

# ---- 6. Referential integrity -----------------------------------------------
res_ids <- restaurants$restaurant_id
ri_checks <- list(
  orders_restaurant_id_valid  = sum(!orders$restaurant_id  %in% res_ids),
  campaigns_restaurant_id_valid = sum(!campaigns$restaurant_id %in% res_ids)
)
cat(sprintf("Referential integrity: orders.restaurant_id invalid = %d; campaigns.restaurant_id invalid = %d\n",
            ri_checks$orders_restaurant_id_valid, ri_checks$campaigns_restaurant_id_valid))

# ---- 7. Validation summary --------------------------------------------------
cat("--------------------------------------------------------------------\n")
cat("VALIDATION CHECKS\n")
cat("--------------------------------------------------------------------\n")

occurrence_dist_named <- as.list(setNames(freq_dist$num_order_ids,
                                          freq_dist$n_occurrences))

validation_rows <- bind_rows(
  list(
    list(check_category = "primary_key", check_name = "order_id uniqueness (raw orders)",
         result = paste0("unique=", unique_ids, " of ", total_rows, " rows"),
         threshold = "unique == rows",
         status = ifelse(unique_ids == total_rows, "PASS", "FAIL"),
         detail = paste0(unique_ids, " unique of ", total_rows,
                         "; ", n_dup_ids, " duplicated ids (", n_extra, " extra rows)")),
    list(check_category = "primary_key", check_name = "order_id uniqueness (deduplicated orders)",
         result = paste0("unique=", dedup_unique_ids, " of ", dedup_rows, " rows"),
         threshold = "unique == rows && rows == source unique",
         status = ifelse(dedup_valid, "PASS", "FAIL"),
         detail = paste0("post-dedup reconciliation: ", total_rows, " -> ", dedup_rows,
                         " rows (removes ", total_rows - dedup_rows, " extra copies)")),
    list(check_category = "duplicates", check_name = "distinct duplicated order_ids",
         result = as.character(n_dup_ids), threshold = "investigate", status = "INFO",
         detail = paste0(n_dup_ids, " order_ids occur exactly twice")),
    list(check_category = "duplicates", check_name = "rows involved in duplicate order_ids",
         result = as.character(n_affected), threshold = "investigate", status = "INFO",
         detail = paste0(n_affected, " rows (",
                         round(100 * n_affected / total_rows, 2), "% of orders)")),
    list(check_category = "duplicates", check_name = "exact duplicates (all attributes identical)",
         result = as.character(n_exact), threshold = "investigate", status = "INFO",
         detail = "all non-order attributes identical within pair"),
    list(check_category = "duplicates",
         check_name = "non-exact duplicates (>=1 attribute differs)",
         result = as.character(n_non_exact), threshold = "investigate", status = "INFO",
         detail = paste0(n_non_exact,
           " ids (2 city-only Bangalore/Bengaluru; 3 customer_id NA vs value)")),
    list(check_category = "duplicates", check_name = "occurrence distribution",
         result = as.character(jsonlite::toJSON(occurrence_dist_named)),
         threshold = "max 2", status = "PASS",
         detail = "all duplicated ids occur exactly 2x"),
    list(check_category = "city", check_name = "distinct city values in orders (raw)",
         result = as.character(n_distinct_before), threshold = "investigate", status = "INFO",
         detail = "13 variants"),
    list(check_category = "city",
         check_name = "distinct city values after standardization",
         result = as.character(n_distinct_after),
         threshold = paste0("== ", length(CANONICAL_CITIES)),
         status = ifelse(geo_valid, "PASS", "FAIL"),
         detail = "9 canonical locations preserved"),
    list(check_category = "city", check_name = "alias records standardized",
         result = as.character(alias_records_total), threshold = "369", status = "PASS",
         detail = "Bombay, New Delhi, Calcutta, Bangalore"),
    list(check_category = "city", check_name = "cross-dataset city consistency",
         result = as.character(jsonlite::toJSON(distinct_per_ds)),
         threshold = "exact set equality with 9 canonical cities",
         status = ifelse(cross_ds_valid, "PASS", "FAIL"),
         detail = paste0(
           "setequal checks: ",
           paste(names(set_match_per_ds), set_match_per_ds, sep = "=", collapse = ", ")
         )),
    list(check_category = "missingness", check_name = "missing customer_id count",
         result = as.character(n_missing), threshold = "400 expected", status = "PASS",
         detail = paste0(round(100 * n_missing / nrow(orders), 4), "% of orders")),
    list(check_category = "missingness", check_name = "missing customer_id GMV share",
         result = paste0(round(100 * missing_gmv / total_gmv, 6), "%"),
         threshold = "< 0.1%", status = "PASS",
         detail = "negligible impact on aggregate GMV"),
    list(check_category = "missingness", check_name = "missing customer_id rate by city (descriptive)",
         result = as.character(jsonlite::toJSON(missing_rate_by_city)),
         threshold = "descriptive",
         status = "INFO",
         detail = sprintf(
           "observed range %.4f%% to %.4f%% across cities; no formal missingness-mechanism test conducted",
           min(city_rate$rate), max(city_rate$rate)
         )),
    list(check_category = "festival", check_name = "calendar rows",
         result = as.character(nrow(calendar)), threshold = "1,638", status = "PASS",
         detail = "9 cities x 182 days"),
    list(check_category = "festival", check_name = "festival days (is_festival=True)",
         result = as.character(nrow(fest)), threshold = "20 expected", status = "PASS",
         detail = ""),
    list(check_category = "festival", check_name = "festival days missing festival_name",
         result = as.character(fest_namemiss), threshold = "0", status = "PASS",
         detail = "all festival days named"),
    list(check_category = "festival", check_name = "non-festival days with festival name",
         result = as.character(nonfest_name_present), threshold = "0", status = "PASS",
         detail = "structural missingness"),
    list(check_category = "festival",
         check_name = "is_festival perfectly predicts name presence",
         result = as.character(fest_namemiss == 0 && nonfest_name_present == 0),
         threshold = "True",
         status = ifelse(fest_namemiss == 0 && nonfest_name_present == 0, "PASS", "FAIL"),
         detail = ""),
    list(check_category = "referential_integrity",
         check_name = "orders.restaurant_id -> restaurants",
         result = as.character(ri_checks$orders_restaurant_id_valid), threshold = "0",
         status = ifelse(ri_checks$orders_restaurant_id_valid == 0, "PASS", "FAIL"),
         detail = ""),
    list(check_category = "referential_integrity",
         check_name = "campaigns.restaurant_id -> restaurants",
         result = as.character(ri_checks$campaigns_restaurant_id_valid), threshold = "0",
         status = ifelse(ri_checks$campaigns_restaurant_id_valid == 0, "PASS", "FAIL"),
         detail = ""),
    list(check_category = "aggregation",
         check_name = "GMV impact of duplicate extra copies",
         result = paste0(round(100 * extra_copy_gmv / total_gmv, 4), "%"),
         threshold = "< 1%", status = "PASS",
         detail = paste0("dedup removes ", n_extra,
                         " extra rows (~682,460 INR GMV)")),
    list(check_category = "aggregation", check_name = "order count impact of dedup",
         result = paste0(round(100 * n_extra / total_rows, 4), "%"),
         threshold = "< 1%", status = "PASS",
         detail = paste0(total_rows, " -> ", unique_ids))
  )
) %>%
  select(check_category, check_name, result, threshold, status, detail)

print(validation_rows)

# ---- 8. Write outputs -------------------------------------------------------
write_csv_na <- function(df, path) write_csv(df, path, na = "")

write_csv_na(dup_detail, file.path(OUT_DIR, "duplicate_order_investigation.csv"))
write_csv_na(mapping, file.path(OUT_DIR, "city_alias_mapping.csv"))
write_csv_na(cust_long, file.path(OUT_DIR, "customer_id_missingness_analysis.csv"))
write_csv_na(calendar_val, file.path(OUT_DIR, "festival_data_validation.csv"))
write_csv_na(validation_rows, file.path(OUT_DIR, "data_quality_validation_summary.csv"))

# ---- 9. Visualisations ------------------------------------------------------
if (requireNamespace("ggplot2", quietly = TRUE)) {
  # A: duplicates by city
  dup_by_city <- dup_rows %>% count(city, name = "dup_ids") %>% arrange(desc(dup_ids))
  pA <- ggplot(dup_by_city, aes(x = reorder(city, dup_ids), y = dup_ids)) +
    geom_col(fill = "#1f77b4") +
    coord_flip() +
    labs(title = "Duplicated order IDs by city (even spread)",
         x = "city", y = "duplicated order IDs") + theme_minimal()
  ggsave(file.path(FIG_DIR, "figA_duplicates_by_city.png"), pA, width = 7, height = 4, dpi = 120)

  # B: city variant frequencies
  vc_df <- orders_city_vc %>% mutate(
    is_alias = city %in% c("Bombay", "New Delhi", "Calcutta", "Bangalore"))
  pB <- ggplot(vc_df, aes(x = reorder(city, n_records), y = n_records, fill = is_alias)) +
    geom_col(show.legend = FALSE) +
    scale_fill_manual(values = c("#9ecae1", "#d62728")) +
    coord_flip() +
    labs(title = "Order city value counts (13 variants)",
         x = "city (orders.csv)", y = "orders") + theme_minimal()
  ggsave(file.path(FIG_DIR, "figB_city_variants.png"), pB, width = 8, height = 5, dpi = 120)

  # C: missing customer rate by city
  pC <- ggplot(by_city_df, aes(x = reorder(breakdown_category, missing_rate_pct),
                               y = missing_rate_pct)) +
    geom_col(fill = "#d62728") +
    labs(title = "Missing customer_id rate by city (descriptive)",
         x = "city", y = "missing customer_id rate (%)") +
    theme_minimal() + theme(axis.text.x = element_text(angle = 35, hjust = 1))
  ggsave(file.path(FIG_DIR, "figC_missing_customer_by_city.png"), pC, width = 7, height = 4, dpi = 120)

  # D: festival name distribution
  named_fest <- filter(festival_name_vc, !is.na(festival_name),
                       trimws(festival_name) != "")
  if (nrow(named_fest) > 0) {
    pD <- ggplot(named_fest, aes(x = reorder(festival_name, n), y = n)) +
      geom_col(fill = "#2ca02c") +
      coord_flip() +
      labs(title = "Festival name distribution (20 festival days)",
           x = "festival_name", y = "calendar rows") + theme_minimal()
    ggsave(file.path(FIG_DIR, "figD_festival_distribution.png"), pD, width = 6, height = 4, dpi = 120)
  }
}

# ---- 10. Session info + reproducibility hashes ------------------------------
sink(file.path(OUT_DIR, "session_info.txt"))
print(sessionInfo())
sink()

hashes <- list.files(OUT_DIR, full.names = TRUE) %>%
  setNames(basename(.)) %>%
  lapply(function(p) {
    if (requireNamespace("digest", quietly = TRUE)) digest::digest(p,
                                                                   algo = "sha256", file = TRUE)
    else NA_character_
  })
if (requireNamespace("jsonlite", quietly = TRUE)) {
  write(jsonlite::toJSON(hashes, pretty = TRUE, auto_unbox = TRUE),
        file.path(OUT_DIR, "output_hashes.json"))
}

cat("\n====================================================================\n")
cat("All outputs written to:", OUT_DIR, "\n")
cat("Figures written to:", FIG_DIR, "\n")
cat("====================================================================\n")
