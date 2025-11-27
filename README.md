⚙️ Installation & Setup Guide

Follow the steps below to run CareerCraft on your local machine.

1. Install Python

Make sure Python 3.8+ is installed.
Download from: https://www.python.org/downloads/

Verify installation:

python --version

2. Create a Virtual Environment (Recommended)

Before installing Django, create and activate a virtual environment for clean project isolation.

Windows:
python -m venv venv
venv\Scripts\activate

Mac / Linux:
python3 -m venv venv
source venv/bin/activate


When activated, your terminal should show:

(venv)

3. Install Django

Inside the virtual environment, install Django:

pip install django

4. Clone or Download the Project

Ensure that your main project folder is named:

resume_app


If cloning from GitHub:

git clone https://github.com/Varun-R-Y/Careercraft.git


Rename folder if required:

mv Careercraft resume_app


Navigate into the project directory:

cd resume_app

5. Apply Migrations

Before starting the server, apply database migrations:

python manage.py migrate

6. Run the Development Server

Start the Django development server:

python manage.py runserver


The project will be available at:

👉 http://127.0.0.1:8000/

7. Admin Panel Login

Use the default admin credentials:

Username: Admin
Password: Admin


Access the admin dashboard at:

👉 http://127.0.0.1:8000/admin
