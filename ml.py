"""Machine learning module: trains two real scikit-learn models at startup.
1. RandomForestClassifier  -> health risk (Low / Moderate / High)
2. GradientBoostingRegressor -> yearly medical expense (in Rs.)
Training data is synthetic (generated from medical-style rules + noise) because
real patient data is private. Mention this honestly in your report/viva."""
import numpy as np
from sklearn.ensemble import RandomForestClassifier, GradientBoostingRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, r2_score

FEATURES = ["age", "bmi", "systolic", "glucose", "cholesterol", "smoker", "activity", "sleep"]
LABELS = ["Low", "Moderate", "High"]


def make_data(n=4000, seed=42):
    r = np.random.default_rng(seed)
    age = r.integers(18, 85, n)
    bmi = r.normal(26, 5, n).clip(15, 45)
    sys_ = r.normal(122, 16, n).clip(85, 200)
    glu = r.normal(100, 25, n).clip(60, 300)
    chol = r.normal(190, 35, n).clip(110, 350)
    smk = r.integers(0, 2, n)
    act = r.integers(0, 4, n)          # 0 = none ... 3 = very active
    slp = r.normal(7, 1.2, n).clip(3, 10)
    score = (0.04 * (age - 40) + 0.09 * (bmi - 25) + 0.035 * (sys_ - 120)
             + 0.025 * (glu - 100) + 0.012 * (chol - 190) + 1.2 * smk
             - 0.45 * act + 0.3 * np.abs(slp - 7.5) + r.normal(0, 0.5, n))
    y = np.digitize(score, np.percentile(score, [50, 85]))
    cost = (6000 + 450 * age + 1500 * (bmi - 25).clip(0) + 25000 * smk
            + 120 * (sys_ - 120).clip(0) + 80 * (glu - 100).clip(0)
            + 9000 * score.clip(0) + r.normal(0, 4000, n)).clip(3000)
    X = np.column_stack([age, bmi, sys_, glu, chol, smk, act, slp])
    return X, y, cost


X, y, cost = make_data()
Xtr, Xte, ytr, yte, ctr, cte = train_test_split(X, y, cost, test_size=0.2, random_state=1)
clf = RandomForestClassifier(n_estimators=150, max_depth=8, random_state=1).fit(Xtr, ytr)
reg = GradientBoostingRegressor(random_state=1).fit(Xtr, ctr)
METRICS = {"accuracy": round(accuracy_score(yte, clf.predict(Xte)) * 100, 1),
           "r2": round(r2_score(cte, reg.predict(Xte)), 3)}
IMPORTANCE = sorted(zip(FEATURES, clf.feature_importances_), key=lambda t: -t[1])


def tips(d, label):
    t = []
    if d["bmi"] >= 25: t.append("Your BMI is above the healthy range (18.5-24.9). Aim for gradual weight loss with a balanced diet.")
    if d["systolic"] >= 130: t.append("Blood pressure is elevated. Cut down on salt and get it checked regularly.")
    if d["glucose"] >= 110: t.append("Fasting glucose is high. Reduce sugar and refined carbs; consider an HbA1c test.")
    if d["cholesterol"] >= 200: t.append("Cholesterol is high. Eat more fibre and less fried food.")
    if d["smoker"]: t.append("Quitting smoking is the single biggest way to lower both your health risk and your medical costs.")
    if d["activity"] <= 1: t.append("Try 30 minutes of brisk walking at least 5 days a week.")
    if d["sleep"] < 6 or d["sleep"] > 9: t.append("Aim for 7-8 hours of sleep every night.")
    if label == "High": t.append("Please consult a doctor for a full check-up soon.")
    return t or ["Great work! Keep up your current lifestyle and do a yearly check-up."]


def predict(d):
    row = np.array([[d[f] for f in FEATURES]], dtype=float)
    p = clf.predict_proba(row)[0]
    k = int(np.argmax(p))
    yearly = float(reg.predict(row)[0])
    return {"label": LABELS[k], "probs": [round(float(x) * 100, 1) for x in p],
            "yearly_cost": round(yearly), "monthly_cost": round(yearly / 12),
            "tips": tips(d, LABELS[k]),
            "importance": [[n.title(), round(float(v) * 100, 1)] for n, v in IMPORTANCE[:5]]}