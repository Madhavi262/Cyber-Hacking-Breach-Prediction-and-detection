import pandas as pd
import joblib


from xgboost import XGBClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler

# Load dataset
df = pd.read_csv("cyber_data.csv")

# Encode categorical column
le = LabelEncoder()
df["protocol_type"] = le.fit_transform(df["protocol_type"])

# Features and target
X = df.iloc[:, :-1]
y = df.iloc[:, -1]

# Split data
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# =========================
# STEP 1: SCALING
# =========================
scaler = StandardScaler()

# Fit only on training data
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# Save scaler
joblib.dump(scaler, "scaler.pkl")

# =========================
# STEP 2: TRAIN MODEL
# =========================
model = XGBClassifier()
model.fit(X_train_scaled, y_train)

# Save model
joblib.dump(model, "xgboost_model.pkl")

print("Model + Scaler trained and saved successfully!")