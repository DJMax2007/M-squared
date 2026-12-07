from flask import Flask, render_template, request
from flask_pymongo import PyMongo
import os
import smtplib
import cloudinary
import cloudinary.uploader
from email.message import EmailMessage
from dotenv import load_dotenv

load_dotenv(override=True)

# MongoDB details
username = os.getenv("MONGO_USERNAME")
password = os.getenv("MONGO_PASSWORD")
cluster = os.getenv("MONGO_CLUSTER")
database = os.getenv("MONGO_DB")

# Email details for smtplib
EMAIL_USER = os.getenv("EMAIL_USER")
EMAIL_USER2 = os.getenv("EMAIL_USER2")
EMAIL_PASS = os.getenv("EMAIL_PASS")

# Cloudinary details
CLOUD_NAME = os.getenv("CLOUD_NAME")
CLOUD_KEY = os.getenv("CLOUD_KEY")
CLOUD_SECRET = os.getenv("CLOUD_SECRET")

app = Flask(
    __name__,
    template_folder=os.path.join(
        os.path.abspath(os.path.dirname(__file__)),
        '..',
        'templates'
    ),
    static_folder=os.path.join(
        os.path.abspath(os.path.dirname(__file__)),
        '..',
        'static'
    )
)

app.config["MONGO_URI"] = (
    f"mongodb+srv://{username}:{password}@{cluster}/{database}"
    "?retryWrites=true&w=majority"
)

mongo = PyMongo(app)

# Global Cloudinary configuration
cloudinary.config(
    cloud_name=CLOUD_NAME,
    api_key=CLOUD_KEY,
    api_secret=CLOUD_SECRET
)


def send_email_notif(
    name, email, phone, issue, description,
    file_url=None, ai_analysis=None
):

    original_feedback = f"""
New Issue Created:

Name: {name}
Email: {email}
Phone: {phone}
Issue Type: {issue}

Description:
{description}

File Link: {file_url if file_url else 'No file uploaded'}
"""

    # Customer email
    customer_msg = EmailMessage()

    customer_msg["Subject"] = "FormX Feedback Confirmation"
    customer_msg["From"] = EMAIL_USER
    customer_msg["To"] = email

    customer_msg.set_content(f"""
Hello {name},

Thank you for submitting your feedback.

Here is a copy of your submission:

{original_feedback}
""")

    # Administrator email
    admin_msg = EmailMessage()

    admin_msg["From"] = EMAIL_USER
    admin_msg["To"] = ", ".join(
        [EMAIL_USER, EMAIL_USER2]
    )

    if ai_analysis is not None:

        priority = ai_analysis["priority"].replace(
            "_", " "
        ).upper()

        admin_msg["Subject"] = (
            f"FormX | {priority} PRIORITY | {issue}"
        )

        analysis_content = f"""

AI ANALYSIS

Category: {ai_analysis["category"]}
Subcategory: {ai_analysis["subcategory"]}
Priority: {priority}

Priority Reason:
{ai_analysis["priority_reason"]}

Summary:
{ai_analysis["summary"]}

Suggested Response (Requires Administrator Review):
{ai_analysis["suggested_response"]}
"""

    else:

        admin_msg["Subject"] = (
            f"FormX | UNCLASSIFIED | {issue}"
        )

        analysis_content = """

AI ANALYSIS

AI analysis is currently unavailable.
Manual classification is required.
"""

    admin_msg.set_content(
        original_feedback + analysis_content
    )

    # Connect to SMTP server
    print("Connecting to SMTP server...")

    with smtplib.SMTP(
        "smtp.gmail.com", 587, timeout=30
    ) as smtp:

        print("Connected to SMTP server")

        smtp.starttls()

        print("TLS connection established")

        smtp.login(EMAIL_USER, EMAIL_PASS)

        print("SMTP login successful")

        # Send administrator email
        try:
            refused = smtp.send_message(admin_msg)

            if refused:
                print("Some administrator recipients were refused")
            else:
                print("Administrator email sent successfully")

        except Exception as e:
            app.logger.error(
                "Administrator email error: %s", e
            )

        # Send customer email
        try:
            smtp.send_message(customer_msg)

            print("Customer email sent successfully")

        except Exception as e:
            app.logger.error(
                "Customer email error: %s", e
            )


def handle_file_upload(file):

    if not file or not file.filename:
        return None

    filename = file.filename
    ext = os.path.splitext(filename)[1].lower()

    allowed_exts = [
        '.jpg', '.jpeg', '.png', '.gif', '.pdf'
    ]

    if ext not in allowed_exts:
        raise ValueError("Unsupported file type")

    file.seek(0, os.SEEK_END)

    size_mb = file.tell() / (1024 * 1024)

    file.seek(0)

    if size_mb > 2:
        raise ValueError(
            f"{filename} file too large (max 2MB)"
        )

    resource_type = "raw" if ext == '.pdf' else "image"

    upload_result = cloudinary.uploader.upload(
        file,
        resource_type=resource_type,
        type="upload",
        filename=filename
    )

    return (
        upload_result.get("secure_url")
        or upload_result.get("url")
    )


@app.route('/')
def home():

    return render_template('feedback.html')


@app.route('/submit', methods=['POST'])
def submit():

    print("New feedback submission received")

    name = request.form.get('name')
    email = request.form.get('email')
    phone = request.form.get('phone', '').strip()
    issue = request.form.get('issue')
    description = request.form.get('description')
    file = request.files.get('upload')

    if not all([name, email, issue, description]):
        return render_template(
            "errorpage.html",
            error_message="Required fields are missing"
        ), 400

    # Adding the "+" sign for storage purpose
    if phone != '':
        phone = '+' + phone

    # Handle file upload
    file_url = None

    try:

        file_url = handle_file_upload(file)

        print("File upload processing completed")

    except Exception as e:

        return render_template(
            "errorpage.html",
            error_message=str(e)
        ), 400

    # AI analysis
    ai_analysis = None

    try:

        print("Starting AI analysis...")

        if __package__:
            from .gemini import analyze_feedback
        else:
            from gemini import analyze_feedback

        ai_analysis = analyze_feedback(
            issue, description
        )

        print("AI analysis completed successfully")

        print("Category:", ai_analysis["category"])
        print("Subcategory:", ai_analysis["subcategory"])
        print("Priority:", ai_analysis["priority"])

    except Exception as e:

        app.logger.warning(
            "AI analysis failed: %s", type(e).__name__
        )

    # Save feedback to MongoDB
    try:

        print("Saving feedback to MongoDB...")

        mongo.db.users.insert_one({
            'name': name,
            'email': email,
            'phone': phone,
            'issue': issue,
            'description': description,
            'file': file_url,
            'ai_analysis': ai_analysis
        })

        print("Feedback saved successfully")

    except Exception as e:

        app.logger.error(
            "Database error: %s", type(e).__name__
        )

        return render_template(
            "errorpage.html",
            error_message="Something went wrong"
        ), 500

    # Send email notifications
    try:

        print("Starting email notifications...")

        send_email_notif(
            name,
            email,
            phone,
            issue,
            description,
            file_url,
            ai_analysis
        )

    except Exception as e:

        app.logger.error(
            "Email error: %s: %s",
            type(e).__name__,
            str(e)
        )

    print("Feedback submission completed")

    return render_template(
        "success.html",
        name=name
    )


if __name__ == '__main__':
    app.run(debug=True)