
Installation & Setup Guide

Follow the steps below to run "CareerCraft" on your local machine.

1. Install Python**

Make sure **Python 3.8+** is installed.
Download from: [https://www.python.org/downloads/](https://www.python.org/downloads/)

Verify installation:

-----bash-------

python --version
------------------------

2. Install Django**

If Django is not already installed, use:

```bash
pip install django
```

---

 3. Clone or Download the Project**

Ensure that the main project folder is named:

```
resume_app
```

If cloning from GitHub:

```bash
git clone https://github.com/your-username/CareerCraft.git
```

Rename folder if needed:

```bash
mv CareerCraft resume_app
```

Navigate into the folder:

```bash
cd resume_app
```

---

 4. Install Required Dependencies

If a `requirements.txt` file exists:

```bash
pip install -r requirements.txt
```

---

5. Apply Migrations

```bash
python manage.py migrate
```

---
6. Run the Development Server

```bash
python manage.py runserver
```

The project will run at:

👉 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

---

7. Admin Panel Login

You can directly log in using the admin credentials:

```
Username: Admin
Password: Admin
```

Admin panel URL:

👉 [http://127.0.0.1:8000/admin](http://127.0.0.1:8000/admin)

