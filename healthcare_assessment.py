import requests
import time
import re
import json

API_KEY = "ak_ece9769c07f867a32a3c206713c4840ce47212085e106511"
BASE_URL = "https://assessment.ksensetech.com/api/patients"
HEADERS = {"x-api-key": API_KEY}


# ----------------------------
# Risk-scoring helper functions
# ----------------------------

def parse_bp(bp):
    """Parse blood pressure '120/80' -> (120, 80)."""
    try:
        match = re.match(r"(\d+)\s*/\s*(\d+)", str(bp))
        if not match:
            return None, None
        return int(match.group(1)), int(match.group(2))
    except Exception:
        return None, None


def get_bp_score(bp):
    systolic, diastolic = parse_bp(bp)
    if systolic is None or diastolic is None:
        return 0
    if systolic < 120 and diastolic < 80:
        return 1
    elif 120 <= systolic <= 129 and diastolic < 80:
        return 2
    elif (130 <= systolic <= 139) or (80 <= diastolic <= 89):
        return 3
    elif systolic >= 140 or diastolic >= 90:
        return 4
    return 0


def get_temp_score(temp):
    try:
        t = float(temp)
    except Exception:
        return 0
    if t <= 99.5:
        return 0
    elif 99.6 <= t <= 100.9:
        return 1
    elif t >= 101.0:
        return 2
    return 0


def get_age_score(age):
    try:
        a = int(age)
    except Exception:
        return 0
    if a < 40:
        return 1
    elif 40 <= a <= 65:
        return 1
    elif a > 65:
        return 2
    return 0


# ----------------------------
# Fetch all patient data
# ----------------------------

def fetch_all_patients():
    """Fetch all patients safely with retries and pagination fallback."""
    all_patients = []
    page = 1

    while True:
        for attempt in range(3):  
            try:
                resp = requests.get(
                    BASE_URL,
                    headers=HEADERS,
                    params={"page": page, "limit": 5}
                )

                if resp.status_code in [429, 500, 503]:
                    print(f"Server busy (status {resp.status_code}) — retrying...")
                    time.sleep(2)
                    continue

                resp.raise_for_status()
                data = resp.json()
                patients = data.get("data", [])
                if not patients:
                    print("No more patients found — stopping.")
                    return all_patients

                all_patients.extend(patients)
                print(f"Fetched page {page} ({len(patients)} records)")

                has_next = data.get("pagination", {}).get("hasNext", False)
                total_pages = data.get("pagination", {}).get("totalPages")

                if not has_next or (total_pages and page >= total_pages):
                    print("All pages fetched successfully.")
                    return all_patients

                page += 1
                time.sleep(0.5)
                break  

            except Exception as e:
                print(f"Error fetching page {page}, attempt {attempt+1}: {e}")
                time.sleep(1)
                if attempt == 2:
                    print(f"Skipping page {page} after multiple failures.")
                    page += 1
                    break
    return all_patients



# ----------------------------
# Evaluate and categorize patients
# ----------------------------

def evaluate_patients(patients):
    high_risk, fever, data_issues = set(), set(), set()

    for p in patients:
        pid = p.get("patient_id")
        bp = p.get("blood_pressure")
        temp = p.get("temperature")
        age = p.get("age")

        invalid_bp = not bp or not re.match(r"^\d+/\d+$", str(bp))
        invalid_temp = False
        try:
            float(temp)
        except Exception:
            invalid_temp = True
        invalid_age = not str(age).isdigit()

        if invalid_bp or invalid_temp or invalid_age:
            data_issues.add(pid)

        if invalid_bp and invalid_temp and invalid_age:
            continue

        bp_score = get_bp_score(bp) if not invalid_bp else 0
        temp_score = get_temp_score(temp) if not invalid_temp else 0
        age_score = get_age_score(age) if not invalid_age else 0

        total_score = bp_score + temp_score + age_score

        if total_score >= 4:
            high_risk.add(pid)

        try:
            if float(temp) >= 99.6:
                fever.add(pid)
        except Exception:
            pass

    return {
        "high_risk_patients": list(high_risk),
        "fever_patients": list(fever),
        "data_quality_issues": list(data_issues)
    }


# ----------------------------
# Submit results
# ----------------------------

def submit_results(results):
    url = "https://assessment.ksensetech.com/api/submit-assessment"
    headers = {"x-api-key": API_KEY, "Content-Type": "application/json"}
    try:
        res = requests.post(url, headers=headers, json=results)
        res.raise_for_status()
        print("\n Submission Response:")
        print(json.dumps(res.json(), indent=2))
    except Exception as e:
        print(f"Submission failed: {e}")


# ----------------------------
# Main execution
# ----------------------------

if __name__ == "__main__":
    print("Fetching patients...")
    patients = fetch_all_patients()
    print(f"Total patients fetched: {len(patients)}")

    result = evaluate_patients(patients)
    print("\nGenerated Results:")
    print(json.dumps(result, indent=2))

    submit_results(result)
