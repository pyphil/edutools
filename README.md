

<div align="center">
  <img src="./edutools_home/static/images/edutools_gear.png" alt="eduTools">
</div>
<div align="center">
<b>eduTools</b>
</div>

# eduTools

*eduTools* is a collection of Django web applications that have been developed to meet the needs of the teaching staff at our secondary school. The applications are currently only available in German. 

*eduTools* contains: 
- **Booking tool:** for rooms and equipment. Students can enter their names on a digital borrowing list for iPads and their pens.
- The booking tool includes a **Support Ticket System** for all devices to make work easier for school administrators.
- **WLAN Codes:** Issue/display of Wi-Fi codes for students, which also includes management of permanent Wi-Fi codes for the admins.
- **MKR:** An application that enables the NRW media competence framework to be developed collaboratively and presented in a padlet-like structure. There is also a subject-specific export option for the internal curricula.
- **eduCards:** Digital pin boards for collecting ideas, material and results with a class. Students join by QR code or link without an account and can post text, images, files and links. Teachers can allow comments and likes, approve posts before they appear and share boards with colleagues.
- **Library Manager:** A simple school library management system including a function to borrow books from the library.
- **QR Code Generator** with management of the generated codes
- **Appointment:** Enables parents to book an appointment, e.g. for the school's registration procedure, while school staff can manage the appointments and print lists in the backend.
- **Terminfinder:** Finds a date for meetings. Teachers suggest lessons, times or whole days, colleagues vote with their account and parents or guests by link or QR code without an account. Includes invitations and reminders by e-mail and a calendar file for the final date. Polls are deleted automatically 30 days after the last suggested date.
- **Activity:** Enables parents to book different kind of activities, e.g. to organize the Open Day. Booking stays closed until it is opened in the management page.
- **AG-Wahl (club election):** Students choose their first, second and third wish for the school's clubs with a personal code, without an account. Staff import the class lists, print the codes as slips with QR codes, let *eduTools* assign the students by wish and maximum group size, adjust the result by hand and print the lists by club or class. Admins (staff status) and members of the group `clubs_admin` manage the election.
- **Digital notice board** also displaying the school's substitute teacher schedule

*eduTools* includes self-registration for teachers based on their school email addresses. All applications share one design and work on computers, tablets and phones.

[View screenshots](#screenshots)

---
### DE

*eduTools* ist eine Sammlung an Django-Web-Applikationen, die entlang der Bedürfnisse des Kollegiums an unserer weiterführenden Schule entwickelt wurden. Die Anwendungen sind bisher nur auf Deutsch verfügbar. 

*eduTools* enthält: 
- **Buchungstool:** für Räume und Geräte. Schüler können sich in eine digitale Ausleihliste für iPads und deren Stifte eintragen.
- im Buchungstool enthalten ist ein **Support Ticket System** für alle Geräte um den Schuladministatoren die Arbeit zu erleichtern.
- **WLAN-Codes:** Ausgabe/Anzeige von WLAN-Codes für Schüler:innen, das auch eine Verwaltung von Dauer-WLAN-Codes für die Admins enthält.
- **MKR:** Eine Anwendung, die es ermöglich den NRW Medienkompetenzrahmen kollaborativ zu erarbeiten und in einer Padlet-artigen Struktur darzustellen. Zudem gibt es eine fachspezifische Exportmöglichkeit für die internen Lehrpläne.
- **eduCards:** Digitale Pinnwände, um mit einer Lerngruppe Ideen, Material und Ergebnisse zu sammeln. Schüler:innen machen per QR-Code oder Link ohne eigenes Konto mit und können Texte, Bilder, Dateien und Links einstellen. Lehrkräfte können Kommentare und Likes erlauben, Beiträge vor der Veröffentlichung freigeben und Boards mit Kolleg:innen teilen.
- **Library Manager:** Eine einfache Schulbibliotheksverwaltung inklusive Ausleihfunktion.
- **QR-Code Generator** mit Verwaltung der generierten Codes
- **Termin:** Ermöglicht es den Eltern, einen Termin zu buchen, z. B. für das Anmeldeverfahren der Schule, während das Schulpersonal die Termine verwalten und Listen im Backend drucken kann.
- **Terminfinder:** Findet einen gemeinsamen Termin. Lehrkräfte schlagen Unterrichtsstunden, Uhrzeiten oder ganze Tage vor, das Kollegium stimmt mit eigenem Konto ab, Eltern und Gäste per Link oder QR-Code ohne Konto. Mit Einladungen und Erinnerungen per E-Mail und Kalenderdatei für den finalen Termin. Umfragen werden 30 Tage nach dem letzten vorgeschlagenen Termin automatisch gelöscht.
- **Aktivität:** Ermöglicht es den Eltern, verschiedene Arten von Aktivitäten zu buchen, z.B. für den Tag der offenen Tür. Die Buchung ist gesperrt, bis sie in der Verwaltung freigeschaltet wird.
- **AG-Wahl:** Schüler:innen geben mit einem persönlichen Wahlcode ohne eigenes Konto ihren Erst-, Zweit- und Drittwunsch für die Arbeitsgemeinschaften ab. Das Kollegium importiert die Klassenlisten, druckt die Codes als Zettel mit QR-Code, lässt nach Wünschen und maximaler Gruppengröße automatisch zuordnen, passt das Ergebnis von Hand an und druckt Listen nach AG oder Klasse. Verwalten können die Wahl Admins (Mitarbeiter-Status) und Mitglieder der Gruppe `clubs_admin`.
- **Digitales Schwarzes Brett** mit Vertretungsplanansicht

*eduTools* enthält eine Selbstregistrierung für Lehrkräfte basierend auf deren Dienst-E-Mail-Adressen. Alle Anwendungen haben ein einheitliches Design und funktionieren auf Computer, Tablet und Smartphone.

[Zu den Screenshots](#screenshots)


## Screenshots

Click an image to enlarge it. All names and data are fictitious.

<p align="center">
  <a href="docs/screenshots/home.webp"><img src="docs/screenshots/home.webp" alt="Start page with all applications" width="100%"></a>
  <br><sub>Start page with all applications</sub>
</p>

<p align="center">
  <a href="docs/screenshots/educards.webp"><img src="docs/screenshots/educards.webp" alt="eduCards: a board with posts from students" width="100%"></a>
  <br><sub>eduCards: a board with posts from students</sub>
</p>

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/screenshots/booking.webp"><img src="docs/screenshots/booking.webp" alt="Booking tool: weekly plan" width="100%"></a><br><sub>Booking tool: weekly plan</sub></td>
    <td width="50%" valign="top"><a href="docs/screenshots/userlist.webp"><img src="docs/screenshots/userlist.webp" alt="Booking tool: digital iPad user list" width="100%"></a><br><sub>Booking tool: digital iPad user list</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/screenshots/tickets.webp"><img src="docs/screenshots/tickets.webp" alt="Support tickets" width="100%"></a><br><sub>Support tickets</sub></td>
    <td width="50%" valign="top"><a href="docs/screenshots/wlan.webp"><img src="docs/screenshots/wlan.webp" alt="WLAN codes" width="100%"></a><br><sub>WLAN codes</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/screenshots/educards-boards.webp"><img src="docs/screenshots/educards-boards.webp" alt="eduCards: board overview" width="100%"></a><br><sub>eduCards: board overview</sub></td>
    <td width="50%" valign="top"><a href="docs/screenshots/mkr.webp"><img src="docs/screenshots/mkr.webp" alt="MKR: media competence framework" width="100%"></a><br><sub>MKR: media competence framework</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/screenshots/library.webp"><img src="docs/screenshots/library.webp" alt="Library manager" width="100%"></a><br><sub>Library manager</sub></td>
    <td width="50%" valign="top"><a href="docs/screenshots/qrcodes.webp"><img src="docs/screenshots/qrcodes.webp" alt="QR code generator" width="100%"></a><br><sub>QR code generator</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/screenshots/appointment.webp"><img src="docs/screenshots/appointment.webp" alt="Appointments: administration" width="100%"></a><br><sub>Appointments: administration</sub></td>
    <td width="50%" valign="top"><a href="docs/screenshots/activity.webp"><img src="docs/screenshots/activity.webp" alt="Activities: booking for parents" width="100%"></a><br><sub>Activities: booking for parents</sub></td>
  </tr>
</table>

<p align="center">
  <a href="docs/screenshots/noticeboard.webp"><img src="docs/screenshots/noticeboard.webp" alt="Digital notice board with substitute teacher schedule" width="100%"></a>
  <br><sub>Digital notice board with substitute teacher schedule</sub>
</p>

<p align="center">
  <a href="docs/screenshots/mobile.webp"><img src="docs/screenshots/mobile.webp" alt="On the phone: start page, booking tool and eduCards" width="100%"></a>
  <br><sub>On the phone: start page, booking tool and eduCards</sub>
</p>

## Setup Development Server

### Create and activate a Virtual Environment (optional)
```
python3 -m venv .venv       (on Windows: python -m venv .venv)

source .venv/bin/activate   (on Linux and MacOS)

.venv/Scripts/activate      (on Windows)

```

### Get the source code
```
git clone https://github.com/pyphil/edutools.git
```

### Install requirements in virtual environment
```
pip install -r requirements.txt
```

### Migrate database
```
python manage.py migrate
```

### Create superuser for eduTools and Django's /admin/
```
python manage.py createsuperuser
```

### Create sample data (optional)
```
python manage.py seed_demo
```
Fills all applications with sample data and creates test accounts, e.g. `admin` and the teacher `mueller`, both
with the password `demo1234`. The command lists all accounts at the end. It only runs with `DEBUG=True`. Running it again does not create duplicates. `--flush` first **deletes all content** of the
applications, including eduCards boards with their files, QR codes, polls and the AG-Wahl. User accounts are kept.

### Run local development server
```
python manage.py runserver
```

## User groups

`python manage.py migrate` creates the user groups that eduTools uses. Groups that already exist keep their members and
permissions, missing ones are added, also when updating an older installation. Admins assign the groups in the user menu
under *Benutzerprofile* or in the Django admin. Do not rename the groups, the applications look them up by name.

| Group | Members |
| --- | --- |
| `teachers` | Teachers, added automatically by the self-registration |
| `activity_admin` | Manage the activities |
| `appointment_admin` | Manage the appointments and see the booking data (staff status is not enough, superusers always have access) |
| `clubs_admin` | Manage the AG-Wahl (club election) |
| `library_admin` | Manage the library |

Except for `appointment_admin`, users with staff status have these rights without being in the group.

## Using .env for settings
The project its sensitive settings from a local .env file using django-environ. 
Copy [.env.example](.env.example) to .env and adjust the values for your environment, e.g. for the django secret key, allowed hosts and the email configuration.

For local development, set DEBUG=True, for production always DEBUG=False.

## Simple Production Setup

The following section describes a simple production setup for running eduTools on a Linux server.

> This is a basic deployment example. Depending on your hosting environment, you may need to adjust paths, database settings, web server configuration and security settings.

### Recommended production settings

In production, your `.env` file should contain at least:

```env
DEBUG=False
SECRET_KEY=replace-this-with-a-long-random-secret-key
ALLOWED_HOSTS=example.com,www.example.com
CSRF_TRUSTED_ORIGINS=https://example.com,https://www.example.com

EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@example.com
EMAIL_HOST_PASSWORD=your-email-password
DEFAULT_FROM_EMAIL=your-email@example.com
```

All mails (registration, password reset, appointments, Wi-Fi codes, support tickets) are sent from
`DEFAULT_FROM_EMAIL`. It must be set, otherwise no mails can be sent; `python manage.py check` shows a warning
if it is missing. The sender address can no longer be set in the admin area or in the booking tool: when
updating an older installation, `python manage.py migrate` shows the addresses used so far if they differ from
`DEFAULT_FROM_EMAIL`.

Name and logo of the institution, the links to the legal notice and privacy policy, the login hint and the text
of the registration mail (placeholder `#LINK#`) are edited by admins in the user menu under *eduTools Settings*;
a default mail text is created with the database. Errors while sending mails are logged to the web server error log (or to `LOG_FILE`, if set).

The Terminfinder deletes expired polls by itself, once a day when somebody opens the start page or the Terminfinder.
No cron job is needed. If polls have to be deleted on time even when nobody uses eduTools (e.g. during the holidays),
run `python manage.py delete_expired_polls` daily.

eduCards limits how fast guests can post cards, files, comments and likes. One limit applies per person, a much
higher one per IP address and board, so that whole classes behind the school's IP address can work on a board at the
same time. The numbers are in `eduCards/limits.py` and can be changed with `EDUCARDS_RATELIMITS` in `settings.py`. Without a
shared cache, each server process counts on its own, so the actual limits can be somewhat higher.

To send mails through Microsoft 365, use OAuth instead of SMTP, see
[Sending mails with Microsoft 365 (OAuth)](#sending-mails-with-microsoft-365-oauth).

Make sure that:

- `DEBUG` is set to `False`
- `SECRET_KEY` is unique and private
- `ALLOWED_HOSTS` contains your real domain names
- `CSRF_TRUSTED_ORIGINS` contains your HTTPS domain names
- your `.env` file is not committed to Git
- HTTPS is enabled for the domain

### Install the application

Clone the repository on the server:

```bash
git clone https://github.com/pyphil/edutools.git
cd edutools
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the requirements:

```bash
pip install -r requirements.txt
```

Create the `.env` file:

```bash
cp .env.example .env
```

Then edit the `.env` file and adjust the values for production.

### Prepare the database and static files

Run migrations:

```bash
python manage.py migrate
```

Create an admin user:

```bash
python manage.py createsuperuser
```

Collect static files:

```bash
python manage.py collectstatic
```

The `collectstatic` command requires a valid `STATIC_ROOT` setting in your Django settings, for example:

```python
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
```

If the project handles uploaded files, configure media files as well:

```python
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
```

### Run deployment checks

Before going live, run:

```bash
python manage.py check --deploy
```

Review the output and adjust the configuration where necessary.

### Updating an existing production installation

To update an existing installation:

```bash
git pull
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic
```

Afterwards, restart the application using your hosting environment's restart mechanism.

### Sending mails with Microsoft 365 (OAuth)

Microsoft is phasing out SMTP with user name and password (basic authentication) in Exchange Online. With
`EMAIL_TRANSPORT=graph`, eduTools sends its mails through the Microsoft Graph API with OAuth 2.0 instead. This only
needs outgoing HTTPS, no SMTP port and no additional Python packages. All other mail servers work with
`EMAIL_TRANSPORT=smtp` (default) as before.

**1. Create the sender mailbox.** Create a shared mailbox in the Exchange admin center, e.g. `edutools@example.com`.
Sent mails are stored in its *Sent Items* folder, including registration links and Wi-Fi codes, so limit who has access to it.

**2. Register the app.** In the [Microsoft Entra admin center](https://entra.microsoft.com), go to *App registrations*
and create a new registration (single tenant, no redirect URI). Note the *Directory (tenant) ID* and the
*Application (client) ID*. Under *Certificates & secrets*, create a client secret and copy its *Value* (not the
*Secret ID*). It is only shown once.

> **Important:** Do not add the application permission `Mail.Send` in Entra. It would allow the app to send mails from
> **every** mailbox of your organization. Step 3 grants the permission for the sender mailbox only.

**3. Allow the app to send from this mailbox.** Run the following commands in
[Exchange Online PowerShell](https://learn.microsoft.com/powershell/exchange/connect-to-exchange-online-powershell).
The *Object ID* is the one shown for the app under *Enterprise applications*, not the one under *App registrations*.

```powershell
Connect-ExchangeOnline
New-ServicePrincipal -AppId "<client ID>" -ObjectId "<object ID>" -DisplayName "eduTools"
New-ManagementScope -Name "eduTools mailbox" -RecipientRestrictionFilter "EmailAddresses -eq 'edutools@example.com'"
New-ManagementRoleAssignment -App "<client ID>" -Role "Application Mail.Send" -CustomResourceScope "eduTools mailbox"
```

Check the result: `InScope` must be `True` for the sender mailbox and `False` for any other mailbox.

```powershell
Test-ServicePrincipalAuthorization -Identity "<client ID>" -Resource "edutools@example.com"
```

**4. Adjust the `.env` file** and restart the application. The `EMAIL_HOST...` settings are not used.

```env
EMAIL_TRANSPORT=graph
MS_GRAPH_TENANT_ID=your-tenant-id
MS_GRAPH_CLIENT_ID=your-client-id
MS_GRAPH_CLIENT_SECRET=your-client-secret
DEFAULT_FROM_EMAIL=edutools@example.com
```

**5. Send a test mail.** It is sent from `DEFAULT_FROM_EMAIL`; errors are shown directly:

```bash
python manage.py sendtestemail your-address@example.com
```

- `ErrorAccessDenied`: the permission from step 3 is missing or not active yet. Changes can take up to 2 hours.
- `AADSTS7000215`: the client secret is wrong, e.g. the *Secret ID* was copied instead of the *Value*.
- `AADSTS7000222`: the client secret has expired.

> **Note:** Client secrets expire after 24 months at the latest. Create a new one in time and replace
> `MS_GRAPH_CLIENT_SECRET`, otherwise eduTools can no longer send mails.

---

## Example: Production Setup on a vServer with Plesk and Phusion Passenger

This setup runs eduTools with **Phusion Passenger** as an Apache module. Plesk manages the domain and https, Passenger is configured with a few Apache directives.

Requirements:

- SSH access to the server
- Python 3 including the `venv` module
- The Passenger module for Apache. Without it, Apache does not know the `Passenger...` directives below.

### Directory structure

The project gets its own folder next to `httpdocs`. Only its `public` subfolder is open to the web:

```text
/var/www/vhosts/example.com/
├── edutools/               <- project directory
│   ├── manage.py
│   ├── passenger_wsgi.py
│   ├── requirements.txt
│   ├── .env
│   ├── .venv/
│   ├── db.sqlite3
│   ├── media/
│   ├── edutools_site/
│   ├── ...
│   └── public/             <- web root, the only directory open to the web!
│       └── static/
└── httpdocs/               (created by Plesk, unused)
```

> **Important:** The web root must point to the `public` folder, never to the project directory itself. Otherwise `.env` (passwords, secret key) and `db.sqlite3` (all data) could be downloaded from the internet.

**Alternative: project directly in `httpdocs`.** This works as well. Use `/var/www/vhosts/example.com/httpdocs` instead of `/var/www/vhosts/example.com/edutools` in all steps and set the web root to `httpdocs/public`. Before cloning, `httpdocs` must be empty (Plesk creates placeholder files there), then use `git clone https://github.com/pyphil/edutools.git httpdocs`. The separate folder is recommended because `httpdocs` is the default web root: if that setting is ever missing or reset, nothing private is exposed.

### Get the source code

Connect to the server using SSH. Use the system user of the domain, not `root`, so that the application can write to its own files.

```bash
cd /var/www/vhosts/example.com
git clone https://github.com/pyphil/edutools.git edutools
cd edutools
mkdir -p public tmp
```

### Create virtual environment and install requirements

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The virtual environment contains absolute paths. If you move the project directory or change the Python version, delete `.venv` and create it again.

### Configure the `.env` file

Create the production `.env` file:

```bash
cp .env.example .env
```

Edit it:

```bash
nano .env
```

Example:

```env
DEBUG=False
SECRET_KEY=replace-this-with-a-long-random-secret-key
ALLOWED_HOSTS=example.com,www.example.com
CSRF_TRUSTED_ORIGINS=https://example.com,https://www.example.com

EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@example.com
EMAIL_HOST_PASSWORD=your-email-password
DEFAULT_FROM_EMAIL=your-email@example.com
```

### Run migrations and collect static files

```bash
python manage.py migrate
python manage.py collectstatic
```

The static files are collected in `public/static` and are available under `/static/`.

If this is a fresh installation, also create an admin user:

```bash
python manage.py createsuperuser
```

### Create `passenger_wsgi.py`

Create a file named `passenger_wsgi.py` in the project directory, next to `manage.py`:

```python
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "edutools_site.settings")

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
```

### Set the web root in Plesk

- Open your domain
- Go to **Hosting Settings** (the exact name depends on your Plesk version)
- Set the **document root** to `edutools/public`

### Add the Apache directives for Passenger

- Open your domain
- Go to **Apache & nginx Settings**
- Add the following to **Additional directives for HTTPS**:

```apache
PassengerEnabled On
PassengerAppRoot /var/www/vhosts/example.com/edutools
PassengerStartupFile passenger_wsgi.py
PassengerAppType wsgi
PassengerPython /var/www/vhosts/example.com/edutools/.venv/bin/python
```

`PassengerAppRoot` is the project directory, not the `public` folder. `PassengerPython` must be the virtual environment in which the requirements were installed.

### Check that private files are not accessible

Once the site is running, both commands must print `404` (or `403`), never `200`:

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://example.com/.env
curl -s -o /dev/null -w "%{http_code}\n" https://example.com/db.sqlite3
```

If one of them prints `200`, correct the web root immediately. Then replace the `SECRET_KEY` and all passwords in `.env`.

### Restart the application

After changing code, settings or dependencies, restart the application by touching the restart file:

```bash
touch tmp/restart.txt
```

### Useful maintenance commands

Update the application:

```bash
cd /var/www/vhosts/example.com/edutools
git pull
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic
touch tmp/restart.txt
```

Back up the database while the application is running:

```bash
python -c "import sqlite3; sqlite3.connect('db.sqlite3').execute(\"VACUUM INTO 'backup.sqlite3'\")"
```

`backup.sqlite3` must not exist yet. Simply copying `db.sqlite3` is only safe while nothing is being written, e.g. when the
application is stopped.

Check for deployment issues:

```bash
python manage.py check --deploy
```

Remove eduCards files that no card uses any more. eduCards deletes the files together with their card, so this is only
needed once for files that were left behind by older versions. Without `--delete`, the files are only listed:

```bash
python manage.py educards_cleanup_files
python manage.py educards_cleanup_files --delete
```
