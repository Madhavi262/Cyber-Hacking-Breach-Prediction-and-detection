from flask import Flask, request, jsonify, render_template, redirect, url_for, session, flash
from flask import Flask, request, jsonify, render_template
import pandas as pd
from pymongo import MongoClient
from bson.objectid import ObjectId
from werkzeug.security import generate_password_hash, check_password_hash
import joblib
import numpy as np
from functools import wraps
from datetime import datetime, timedelta
import random, smtplib
from email.mime.text import MIMEText
import requests


# -------------------- App Setup --------------------
app = Flask(__name__)

scaler = joblib.load("scaler.pkl")
model = joblib.load("xgboost_model.pkl")

@app.route('/predict', methods=['POST'])
def predict():
    data = request.get_json()

    # Convert input into DataFrame
    X_input = pd.DataFrame([data])

    # Apply same preprocessing
    X_input_scaled = scaler.transform(X_input)

    # Prediction
    prediction = model.predict(X_input_scaled)

    return jsonify({"prediction": int(prediction[0])})

if __name__ == "__main__":
    app.run(debug=True, use_reloader=False)


app.secret_key = "supersecretkey"   # change in production

# -------------------- MongoDB Setup --------------------
client=MongoClient("mongodb+srv://madhavipowar50_db_user:Madhavi%402552@cluster0.7qhzkz0.mongodb.net/?appName=Cluster0")
# client = MongoClient("mongodb+srv://darshan:darshan123@cluster0.2fncy.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0")
db = client["cyber_predictor"]
users_collection = db["users"]
predictions_collection = db["predictions"]  # new collection for logs
notifications_collection = db["notifications"]
FILES_COLLECTION = db["shared_files"]

from flask import request

def get_client_ip():
    if request.headers.getlist("X-Forwarded-For"):
        return request.headers.getlist("X-Forwarded-For")[0]
    return request.remote_addr

# -------------------- Load ML model --------------------
model = joblib.load("xgboost_model.pkl")
scaler = joblib.load("scaler.pkl")

import google.generativeai as genai

genai.configure(api_key="AIzaSyDlJERHZpeyyKbnuW_viRgKjF1YQO0XMrk")
gemini_model = genai.GenerativeModel("models/gemini-2.5-flash-preview-05-20")



#--------------------- Notify Email structure --------------------#

def send_email(to_email, subject, body):
    try:
        sender_email = "pragatikgurav@gmail.com"
        sender_pw = "yvza jroy psyc zeto"  # your app password

        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = sender_email
        msg["To"] = to_email

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender_email, sender_pw)
            server.sendmail(sender_email, [to_email], msg.as_string())
        print(f"Email sent to {to_email} with subject: {subject}")
    except Exception as e:
        print(f"Error sending email to {to_email}: {e}")

# -------------------- Helpers --------------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please login first", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

def approved_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = users_collection.find_one({"_id": ObjectId(session["user_id"])})
        if not user or not user.get("approved", False):
            flash("Your account is not approved yet", "danger")
            return redirect(url_for("home"))
        return f(*args, **kwargs)
    return decorated_function

# -------------------- Routes --------------------
from collections import Counter
from flask import render_template
from datetime import datetime

@app.route("/")
def home():
    # Fetch predictions from your database
    all_preds = list(predictions_collection.find())
    
    # Count each prediction type
    pred_counts = Counter([p["prediction"] for p in all_preds])
    
    # Total predictions
    total_preds = len(all_preds)
    
    # Render the template with stats
    return render_template("index.html",
                           pred_counts=pred_counts,
                           total_preds=total_preds)


# -------- Register --------
import os
from werkzeug.utils import secure_filename

# Define upload folder
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER




@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        contact_number = request.form["contact_number"]
        profile_photo = request.files["profile_photo"]

        # Check duplicate email
        if users_collection.find_one({"username": email}):
            flash("Email already exists", "danger")
            return redirect(url_for("register"))

        # Save photo securely
        filename = secure_filename(profile_photo.filename)
        photo_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        profile_photo.save(photo_path)

        # Store relative path in DB
        relative_path = f"uploads/{filename}"

        # Hash password
        hashed_pw = generate_password_hash(password)

        # Get real client IP
        client_ip = get_client_ip()

        users_collection.insert_one({
            "name": name,
            "username": email,
            "password": hashed_pw,
            "contact_number": contact_number,
            "profile_photo": relative_path,
            "approved": False,
            "role": "user",
            "registered_ip": client_ip,
            "allowed_ips": [client_ip],
        })
        # Notify admin about new registration
        admin_email = "pragatikgurav@gmail.com"  # change if different
        subject = "New User Registration"
        body = f"New user {name} ({email}) registered. Please approve or reject."
        send_email(admin_email, subject, body)
        user_email = email
        subject = "Registration Successfull"
        body = f"hi {name},thank you for registrering on our website.registered email is ({user_email}). regards cyber attack predictor team"
        send_email(user_email, subject, body)        
        flash("Registered successfully! Wait for admin approval.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")




from flask import send_from_directory

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


# -------- Login --------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        latitude = request.form.get("latitude")
        longitude = request.form.get("longitude")
        print("entered with ",username,password,latitude,longitude)
        if not latitude or not longitude:
            flash("Location access required for login", "danger")
            return redirect(url_for("login"))

        user = users_collection.find_one({"username": username})
        if not user:
            flash("Invalid credentials", "danger")
            return redirect(url_for("login"))

        # Track wrong attempts
        wrong_attempts = user.get("wrong_attempts", 0)

        # If account not approved
        if not user.get("approved", False):
            flash("Your account is pending admin approval or banned", "danger")
            return redirect(url_for("login"))

        if check_password_hash(user["password"], password):
            # Correct password → reset attempts
            users_collection.update_one(
                {"_id": user["_id"]},
                {"$set": {"wrong_attempts": 0}}
            )

            # IP check
            current_ip = get_client_ip()
            print("Current IP:", current_ip)
            print("Registered IP:", user.get("registered_ip"))
            print("Allowed IPs:", user.get("allowed_ips", []))
            registered_ip = user.get("registered_ip")
            allowed_ips = user.get("allowed_ips", [])
            if current_ip != registered_ip or current_ip not in allowed_ips:
                flash("Login denied: Unapproved IP detected", "danger")
                subject = "Unapproved IP Login Attempt"
                body = f"Hi {user['name']},\n\nA login attempt was made from an unapproved IP address ({current_ip}). If this was not you, please contact support."
                send_email(user["username"], subject, body)
                return redirect(url_for("login"))

            # Compare last known location
            last_location = user.get("last_location")  # {"lat": ..., "lon": ...}
            if last_location:
                if float(last_location["lat"]) != float(latitude) or float(last_location["lon"]) != float(longitude):
                    # Location changed → ban or deny login
                    users_collection.update_one(
                        {"_id": user["_id"]},
                        {"$set": {
                            "approved": False,
                            "ban_reason": "Banned due to location mismatch"
                        }}
                    )
                    print("Location mismatch. Banning user.")
                    flash("Login denied: Location mismatch. Account temporarily blocked.", "danger")
                    subject = "Account Banned"
                    body = f"Hi {user['name']},\n\nYour account has been temporarily banned due to location mismatch. Contact admin for support."
                    send_email(user["username"], subject, body)
                    return redirect(url_for("login"))

            # Update last location
            users_collection.update_one(
                {"_id": user["_id"]},
                {"$set": {"last_location": {"lat": latitude, "lon": longitude}}}
            )

            # ✅ Set session
            session["user_id"] = str(user["_id"])
            session["contact_number"] = user.get("contact_number")
            session["role"] = user.get("role", "user")
            session["username"] = user.get("name")
            session["profile_photo"] = user.get("profile_photo")

            flash("Login successful", "success")
            return redirect(url_for("predict_page"))

        else:
            # Wrong password
            wrong_attempts += 1
            update = {"wrong_attempts": wrong_attempts}
            if wrong_attempts >= 3:
                update["approved"] = False
                update["ban_reason"] = "Banned due to incorrect password attempts"
                flash("Your account has been banned due to multiple failed login attempts", "danger")
                subject = "Account Banned"
                body = f"Hi {user['name']},\n\nYour account has been temporarily banned due to location mismatch. Contact admin for support."
                send_email(user["username"], subject, body)
            else:
                flash(f"Invalid credentials. Attempt {wrong_attempts}/3", "danger")

            users_collection.update_one({"_id": user["_id"]}, {"$set": update})
            return redirect(url_for("login"))

    return render_template("login.html")



# -------- Logout --------
@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully", "success")
    return redirect(url_for("home"))

# -------- Predict Page --------
@app.route("/predict_page")
@login_required
@approved_required
def predict_page():
    return render_template("predict.html")

# -------- Prediction API --------
@app.route("/predict", methods=["POST"])
@login_required
@approved_required
def predict():
    try:
        if not request.is_json:
            return jsonify({"error": "Invalid input, expected JSON"}), 400

        features = request.json.get("features")
        if not features:
            return jsonify({"error": "Missing 'features' field"}), 400

        data = np.array(features).reshape(1, -1)
        if np.all(data == 0):
            predictions_collection.insert_one({
                "prediction": "No traffic detected (Safe)",
                "timestamp": datetime.utcnow()
            })
            return jsonify({
                "prediction": "No traffic detected (Safe)",
                "prevention": "System idle. No attack prevention needed."
            })

        data_scaled = scaler.transform(data)


        # Predict attack
        y_pred = model.predict(data_scaled)


    except Exception as e:
        import traceback
        print("Prediction error:", traceback.format_exc())
        return jsonify({"error": str(e)}), 500


from datetime import datetime
from collections import Counter

@app.route("/admin_dashboard")
@login_required
def admin_dashboard():
    if session.get("role") != "admin":
        flash("Access denied", "danger")
        return redirect(url_for("home"))

    # Get all predictions
    all_preds = list(predictions_collection.find().sort("timestamp", -1))

    # Format timestamps for readability
    for p in all_preds:
        if "timestamp" in p:
            p["timestamp"] = p["timestamp"].strftime("%d %b %Y, %I:%M %p")

    # Total predictions
    total_preds = len(all_preds)

    # Total users
    total_users = users_collection.count_documents({})  # count all users in DB

    return render_template("admin_dashboard.html",
                           predictions=all_preds,
                           total_preds=total_preds,
                           total_users=total_users)


# -------- Approve Users (Admin only) --------
@app.route("/approve_users", methods=["GET", "POST"])
def approve_users():
    if request.method == "POST":
        action = request.form.get("action")
        user_id = request.form.get("user_id")
        if user_id:
            user = users_collection.find_one({"_id": ObjectId(user_id)})
            if user:
                if action == "approve":
                    users_collection.update_one({"_id": user["_id"]}, {"$set": {"approved": True}})
                    subject = "Account Approved"
                    body = f"Hi {user['name']},\n\nYour account has been approved. You can now log in."
                    send_email(user["username"], subject, body)   
                elif action == "reject":
                    users_collection.delete_one({"_id": user["_id"]})
                    subject = "Account Rejected"
                    body = f"Hi {user['name']},\n\nYour account registration has been rejected by admin."
                    send_email(user["username"], subject, body)
                elif action == "unban":
                    users_collection.update_one(
                        {"_id": user["_id"]},
                        {"$set": {"approved": True, "wrong_attempts": 0, "ban_reason": None}}
                    )
                    subject = "Account Unbanned"
                    body = f"Hi {user['name']},\n\nYour account has been unbanned. You can now log in."
                    send_email(user["username"], subject, body)

    new_users = list(users_collection.find({"approved": False, "ban_reason": {"$exists": False}}))
    banned_users = list(users_collection.find({"approved": False, "ban_reason": {"$exists": True}}))

    return render_template("approve_users.html", new_users=new_users, banned_users=banned_users)





@app.route("/change_password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        old_pw = request.form["old_password"]
        new_pw = request.form["new_password"]

        user = users_collection.find_one({"_id": ObjectId(session["user_id"])})
        if user and check_password_hash(user["password"], old_pw):
            hashed_pw = generate_password_hash(new_pw)
            users_collection.update_one(
                {"_id": ObjectId(session["user_id"])},
                {"$set": {"password": hashed_pw}}
            )
            flash("Password changed successfully", "success")
            return redirect(url_for("home"))
        else:
            flash("Old password is incorrect", "danger")
            return redirect(url_for("change_password"))

    return render_template("change_password.html")



@app.route("/forgot_password", methods=["POST"])
def forgot_password():
    email = request.form["email"]
    user = users_collection.find_one({"username": email})  # assuming username = email
    if not user:
        flash("Email not found", "danger")
        return redirect(url_for("login"))

    # Generate 6-digit code
    code = str(random.randint(100000, 999999))

    # Update password to this OTP
    hashed_pw = generate_password_hash(code)
    users_collection.update_one(
        {"_id": user["_id"]},
        {"$set": {"password": hashed_pw}}
    )

    # Send email
    try:
        sender_email = "pragatikgurav@gmail.com"
        sender_pw = "nmvg ciyg acgt kmaq"
        msg = MIMEText(f"Your temporary password is: {code}")
        msg["Subject"] = "Password Reset"
        msg["From"] = sender_email
        msg["To"] = email

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender_email, sender_pw)
            server.sendmail(sender_email, [email], msg.as_string())

        flash("Temporary password sent to your email", "success")
    except Exception as e:
        flash(f"Error sending email: {e}", "danger")

    return redirect(url_for("login"))

# -------- Edit Profile --------
@app.route("/edit_profile", methods=["GET", "POST"])
def edit_profile():
    if "user_id" not in session:
        flash("Please log in to edit your profile", "danger")
        return redirect(url_for("login"))

    user = users_collection.find_one({"_id": ObjectId(session["user_id"])})

    if request.method == "POST":
        name = request.form["name"]
        contact_number = request.form["contact_number"]
        password = request.form.get("password")  # optional
        profile_photo = request.files.get("profile_photo")

        update_data = {
            "name": name,
            "contact_number": contact_number,
        }

        # Handle password update if entered
        if password.strip():
            update_data["password"] = generate_password_hash(password)

        # Handle profile photo update if uploaded
        if profile_photo and profile_photo.filename:
            filename = secure_filename(profile_photo.filename)
            photo_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            profile_photo.save(photo_path)
            relative_path = f"uploads/{filename}"
            update_data["profile_photo"] = relative_path
            session["profile_photo"] = relative_path  # update session photo too

        # Update DB
        users_collection.update_one(
            {"_id": ObjectId(session["user_id"])},
            {"$set": update_data}
        )

        # Update session name & contact
        session["username"] = name
        session["contact_number"] = contact_number

        flash("Profile updated successfully", "success")
        return redirect(url_for("edit_profile"))

    return render_template("edit_profile.html", user=user)


# -------------------- File Sharing Setup --------------------
from flask import send_from_directory
DOWNLOAD_LOG_COLLECTION = db["download_logs"]

SHARE_FOLDER = "shared_files"
os.makedirs(SHARE_FOLDER, exist_ok=True)
app.config["SHARE_FOLDER"] = SHARE_FOLDER


@app.route("/admin_files", methods=["GET", "POST"])
@login_required
def admin_files():
    if session.get("role") != "admin":
        flash("Access denied", "danger")
        return redirect(url_for("home"))

    if request.method == "POST":
        file = request.files.get("file")
        display_name = request.form.get("display_name")  # NEW
        if file and file.filename:
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config["SHARE_FOLDER"], filename)
            file.save(filepath)

            # Save metadata in DB
            FILES_COLLECTION.insert_one({
                "filename": filename,
                "display_name": display_name if display_name else filename,
                "uploaded_by": session.get("username"),
                "timestamp": datetime.utcnow()
            })

            flash("File uploaded successfully", "success")
        else:
            flash("No file selected", "danger")

    files = list(FILES_COLLECTION.find())
    return render_template("admin_files.html", files=files)



@app.route("/files")
@login_required
@approved_required
def files_page():
    files = list(FILES_COLLECTION.find())
    return render_template("files.html", files=files)



@app.route("/download/<filename>")
@login_required
def download_file(filename):
    user = users_collection.find_one({"_id": ObjectId(session["user_id"])})
    if not user:
        flash("Unauthorized", "danger")
        return redirect(url_for("files_page"))

    # Track downloads
    now = datetime.utcnow()
    DOWNLOAD_LOG_COLLECTION.insert_one({
        "user_id": str(user["_id"]),
        "username": user.get("username"),
        "filename": filename,
        "timestamp": now
    })

    # Check recent downloads
    time_threshold = now - timedelta(minutes=1)
    recent_downloads = DOWNLOAD_LOG_COLLECTION.count_documents({
        "user_id": str(user["_id"]),
        "timestamp": {"$gte": time_threshold}
    })

    if recent_downloads > 5:  # 🚨 5+ downloads in 1 min => ban
        users_collection.update_one(
            {"_id": user["_id"]},
            {"$set": {
                "approved": False,
                "ban_reason": "Banned for inconsistent behaviour (suspicious quick downloads)"
            }}
        )
        flash("Banned due to inconsistent behaviour (suspicious quick downloads)", "danger")
        subject = "Account Banned"
        body = f"Hi {user['name']},\n\nYour account has been temporarily Banned due to inconsistent behaviour (suspicious quick downloads). Contact admin for support."
        send_email(user["username"], subject, body)
        return redirect(url_for("logout"))

    return send_from_directory(app.config["SHARE_FOLDER"], filename, as_attachment=True)

@app.route("/admin_map")
@login_required
def admin_map():
    if session.get("role") != "admin":
        flash("Access denied", "danger")
        return redirect(url_for("home"))

    users = list(users_collection.find({"last_location": {"$exists": True}}))
    user_locations = []

    for u in users:
        loc = u.get("last_location")
        if loc and loc.get("lat") is not None and loc.get("lon") is not None:
            user_locations.append({
                "name": str(u.get("name") or u.get("username", "Unknown")),
                "email": str(u.get("username", "Unknown")),
                "lat": float(loc["lat"]),
                "lon": float(loc["lon"]),
                "status": "banned" if not u.get("approved", True) else "active"
            })

    return render_template("admin_map.html", users=user_locations)





# -------------------- Run App --------------------
if __name__ == "__main__":
    print("🚀 Starting Flask server...")
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=True)

