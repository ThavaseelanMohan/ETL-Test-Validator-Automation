import pandas as pd
import yaml
import os
import logging
from datetime import datetime
from jinja2 import Template
import sys

# ===================== LOGGER SETUP =====================
def setup_logger():
    logger = logging.getLogger("ETL_FRAMEWORK")
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(message)s"
    )

    for log_file, level in [
        ("etl_all.log", logging.INFO),
        ("etl_pass.log", logging.INFO),
        ("etl_fail.log", logging.ERROR)
    ]:
        handler = logging.FileHandler(f"logs/{log_file}")
        handler.setFormatter(formatter)
        handler.setLevel(level)
        logger.addHandler(handler)

    return logger


logger = setup_logger()
test_results = []

# ===================== UTILITY FUNCTIONS =====================
def load_config():
    try:
        with open("config.yaml", "r") as f:
            return yaml.safe_load(f)
    except Exception as e:
        logger.error(f"CONFIG LOAD FAILED: {e}")
        sys.exit(1)


def parse_columns(value):
    try:
        return [v.strip() for v in value.split(",")] if value else []
    except Exception:
        return []


def load_file(file_path, delimiter):
    try:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"{file_path} not found")

        ext = os.path.splitext(file_path)[1].lower()

        if ext in [".csv", ".txt"]:
            df = pd.read_csv(file_path, delimiter=delimiter, dtype=str)
        elif ext in [".xls", ".xlsx"]:
            df = pd.read_excel(file_path, dtype=str)
        else:
            raise ValueError("Unsupported file type")

        if df.empty or len(df) == 0:
            raise ValueError(f"{file_path} is EMPTY")

        return df

    except Exception as e:
        logger.error(f"FILE LOAD ERROR [{file_path}]: {e}")
        sys.exit(1)


def record_result(tc_id, test_name, status, details=""):
    test_results.append({
        "TC_ID": tc_id,
        "Test Case": test_name,
        "Status": status,
        "Details": details
    })

    if status == "PASS":
        logger.info(f"{tc_id} | {test_name} | PASS | {details}")
    else:
        logger.error(f"{tc_id} | {test_name} | FAIL | {details}")


# ===================== VALIDATIONS =====================
def validate_record_count(src, tgt):
    try:
        if len(src) != len(tgt):
            record_result("TC01", "Record Count Validation", "FAIL",
                          f"SRC={len(src)}, TGT={len(tgt)}")
            return False
        record_result("TC01", "Record Count Validation", "PASS")
        return True
    except Exception as e:
        record_result("TC01", "Record Count Validation", "FAIL", str(e))
        return False


def validate_primary_key(df, pk_cols, dataset):
    try:
        duplicates = df.duplicated(subset=pk_cols).sum()
        if duplicates > 0:
            record_result("TC02", f"Primary Key Validation - {dataset}",
                          "FAIL", f"Duplicates={duplicates}")
        else:
            record_result("TC02", f"Primary Key Validation - {dataset}", "PASS")
    except Exception as e:
        record_result("TC02", f"Primary Key Validation - {dataset}", "FAIL", str(e))


def validate_nulls(df, dataset):
    try:
        nulls = df.isnull().sum().sum()
        if nulls > 0:
            record_result("TC03", f"NULL Check - {dataset}", "FAIL",
                          f"Null Count={nulls}")
        else:
            record_result("TC03", f"NULL Check - {dataset}", "PASS")
    except Exception as e:
        record_result("TC03", f"NULL Check - {dataset}", "FAIL", str(e))


def validate_date_tolerance(src, tgt, cols, tolerance):
    for col in cols:
        try:
            src_dates = pd.to_datetime(src[col])
            tgt_dates = pd.to_datetime(tgt[col])
            diff = (src_dates - tgt_dates).abs().dt.days

            if (diff > tolerance).any():
                record_result("TC04", f"Date Tolerance - {col}", "FAIL")
            else:
                record_result("TC04", f"Date Tolerance - {col}", "PASS")
        except Exception as e:
            record_result("TC04", f"Date Tolerance - {col}", "FAIL", str(e))


def validate_amount_threshold(src, tgt, cols, threshold):
    for col in cols:
        try:
            diff = (src[col].astype(float) - tgt[col].astype(float)).abs()
            if (diff > threshold).any():
                record_result("TC05", f"Amount Threshold - {col}", "FAIL")
            else:
                record_result("TC05", f"Amount Threshold - {col}", "PASS")
        except Exception as e:
            record_result("TC05", f"Amount Threshold - {col}", "FAIL", str(e))


def validate_allowed_values(df, rules):
    for col, allowed in rules.items():
        try:
            invalid = df[~df[col].isin(allowed)][col].unique()
            if len(invalid) > 0:
                record_result("TC06", f"Allowed Values - {col}",
                              "FAIL", str(invalid))
            else:
                record_result("TC06", f"Allowed Values - {col}", "PASS")
        except Exception as e:
            record_result("TC06", f"Allowed Values - {col}", "FAIL", str(e))


def validate_range(df, rules):
    for col, limits in rules.items():
        try:
            series = df[col].astype(float)
            if not series.between(limits["min"], limits["max"]).all():
                record_result("TC07", f"Range Validation - {col}", "FAIL")
            else:
                record_result("TC07", f"Range Validation - {col}", "PASS")
        except Exception as e:
            record_result("TC07", f"Range Validation - {col}", "FAIL", str(e))


# ===================== REPORT =====================
def generate_report():
    try:
        df = pd.DataFrame(test_results)
        df.to_csv("reports/etl_testcase_results.csv", index=False)

        template = Template("""
        <h2>ETL Test Execution Report</h2>
        <table border="1">
        <tr><th>TC ID</th><th>Test Case</th><th>Status</th><th>Details</th></tr>
        {% for r in results %}
        <tr>
            <td>{{r.TC_ID}}</td>
            <td>{{r["Test Case"]}}</td>
            <td style="color:{{'green' if r.Status=='PASS' else 'red'}}">
                {{r.Status}}
            </td>
            <td>{{r.Details}}</td>
        </tr>
        {% endfor %}
        </table>
        """)

        with open("reports/etl_testcase_results.html", "w") as f:
            f.write(template.render(results=test_results))

    except Exception as e:
        logger.error(f"REPORT GENERATION FAILED: {e}")


# ===================== MAIN =====================
def main():
    try:
        config = load_config()

        src = load_file(config["source_file"], config["delimiter"])
        tgt = load_file(config["target_file"], config["delimiter"])

        # STOP ALL VALIDATIONS IF RECORD COUNT FAILS
        if not validate_record_count(src, tgt):
            logger.error("CRITICAL FAILURE: RECORD COUNT MISMATCH OR EMPTY FILE")
            generate_report()
            sys.exit(1)

        pk_cols = parse_columns(config["primary_key"])
        validate_primary_key(src, pk_cols, "SOURCE")
        validate_primary_key(tgt, pk_cols, "TARGET")

        validate_nulls(src, "SOURCE")
        validate_nulls(tgt, "TARGET")

        validate_date_tolerance(
            src, tgt,
            parse_columns(config["date_columns"]),
            config["date_tolerance_days"]
        )

        validate_amount_threshold(
            src, tgt,
            parse_columns(config["amount_columns"]),
            config["numeric_threshold"]
        )

        validate_allowed_values(tgt, config["allowed_values"])
        validate_range(tgt, config["range_rules"])

        generate_report()
        logger.info("ETL VALIDATION COMPLETED SUCCESSFULLY")

    except Exception as e:
        logger.error(f"UNEXPECTED ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
