# AI Based Real Time Object Detection and Tracking System


## Local Development Setup

### 1. Clone the Repository

Run in PowerShell, in the folder where you keep your projects:

```powershell
git clone https://github.com/AdelElzayat/project-d.git
cd project-d
```

### 2. Install Dependencies

You only need the parts for your own track (see the table), but installing all of them is fine.

AI (detection and tracking): CV environment + PyTorch step
Analytics:  CV environment 
Backend - Database - Security/QA: Backend environment
Frontend: Frontend
DevOps: Everything + Docker Desktop

#### CV environment (`cv_worker/`)

```powershell
cd cv_worker
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

#### Backend environment (`backend/`)

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

#### Frontend (`frontend/`)

```powershell
cd frontend
npm install
cd ..
```

#### End-to-end tests (`tests/`)

```powershell
cd tests
npm install
cd ..
```

Do **not** download the Playwright browsers yet. That happens later on.

**Notes about virtual environments**

- Each environment is a hidden folder called `.venv`. It is never committed to Git, so everyone creates their own.
- Make sure `(.venv)` appears at the start of your terminal prompt **before** running `pip install`. This confirms you are installing into this project's isolated environment and not your global Python.
- If PowerShell blocks the activation script, run this once in that window and activate again:
```powershell
  Set-ExecutionPolicy -Scope Process Bypass
```
- On Command Prompt use `.venv\Scripts\activate.bat`. On macOS/Linux use `python3.13 -m venv .venv` and `source .venv/bin/activate`.
- To leave an environment, type `deactivate`.
- In VS Code, select the interpreter with `Ctrl+Shift+P`, then `Python: Select Interpreter`, then pick the `.venv` of the folder you are working in.

#### PyTorch + Ultralytics (AI track, and anyone running the CV worker)

PyTorch is **not** in `requirements.txt` yet, because the CUDA version must be installed in the right order. Do it in this order:

1. Activate the CV environment (`cv_worker\.venv`).
2. Go to https://pytorch.org/get-started/locally/ and choose: Stable, Windows, Pip, Python, and the current CUDA version (choose CPU if your PC has no NVIDIA GPU). Copy the command it gives you and run it. It is a large download (several GB), so use a stable connection and run it in your own PowerShell.
3. Check it:
```powershell
   python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```
   `True` means your NVIDIA GPU is working. `False` is fine if you chose CPU. If you have an NVIDIA laptop and get `False`, check that it is plugged in and the GPU is not switched off in power-saving mode.
4. **Only now** install Ultralytics:
```powershell
   pip install ultralytics
```

Never install `ultralytics` first. It can pull in a CPU-only PyTorch that you then have to remove.
(Once the exact versions are added to `cv_worker/requirements.txt`, this section will be simplified.)

### 3. Start the Development Servers

- **Frontend:** `cd frontend`, then `npm run dev`. *(Not available yet. It will work once the frontend app is created.)*
- **Backend:** *(Not available yet. This section will be filled in once the backend entry point exists.)*
- **Whole system with Docker Compose:** *(Not available yet. It will be added by the DevOps track.)*

---

## Project Structure and Owners

| Folder | What it contains | Owner |
|---|---|---|
| `contracts/` | Shared data formats used by everyone | Everyone (changes need approval, see below) |
| `cvcore/detection`, `cvcore/tracking`, `cv_worker/` | YOLO detector, tracker, worker process | Abdelrahman, Baraa |
| `cvcore/analytics`, `cvcore/rules` | Counting, lines, zones, rule engine | Mohammed Shataa |
| `backend/app/api`, `backend/app/services` | REST and WebSocket API | Adel Elzayat |
| `backend/app/db`, `backend/migrations` | Database models and migrations | Omar Attaa |
| `frontend/` | React dashboard | Adel Hagag |
| `deploy/`, CI workflows | Docker, Compose, CI | Azzam |
| `tests/` | End-to-end tests, security checks | Mohammed Samir |

Because there are two Adels and two Mohammeds, use full names or surnames in chat and in Git.

---

## Git Workflow

### Rules

- **Never work directly on `main`.** Always use a feature branch.
- **Never commit** `.env` files, `.venv/`, `node_modules/`, videos, or model weight files (`*.pt`). They are listed in `.gitignore`, but check `git status` before you commit.
- Keep branches and pull requests small, and pull from `main` often.
- Changes to `contracts/` need approval from both the person who produces that data and the person who uses it.

### 1. Update `main` and Create a Feature Branch

```powershell
git checkout main
git pull origin main
git checkout -b feature/<track>-<short-task-name>
```

Example: `git checkout -b feature/backend-health-endpoint`

### 2. Make Your Changes

Complete your assigned task and test it locally.

### 3. Commit Your Changes

```powershell
git status
git add .
git commit -m "feat: explain what you completed"
```

Commit message prefixes: `feat:` new feature, `fix:` bug fix, `test:` tests, `chore:` setup or maintenance.
Example: `git commit -m "feat: add health endpoint"`

### 4. Push Your Branch

```powershell
git push -u origin feature/<track>-<short-task-name>
```

### 5. Create a Pull Request

Go to the repo on GitHub, click **Compare & pull request** (or Pull Requests, then New Pull Request).
Base: `main`. Compare: your feature branch.
Add a clear description of what you did and how to test it, then create the PR.
One teammate reviews it, and it is merged once approved and the automatic checks pass.

Review pairs: AI with AI, Backend with Database, Frontend with DevOps, Analytics with Security/QA.

### 6. After Your PR Is Merged

```powershell
git checkout main
git pull origin main
git branch -d feature/<track>-<short-task-name>
```

### If You Get a Merge Conflict

This happens when someone changed the same lines as you. To fix it:

```powershell
git fetch origin
git merge origin/main
```

1. Git lists the conflicted files. Open them in VS Code. The conflict is marked with `<<<<<<<`, `=======` and `>>>>>>>`.
2. Choose which version to keep (VS Code offers buttons: Accept Current, Accept Incoming, Accept Both), or edit the text by hand. Remove all the marker lines.
3. Save, then:
```powershell
   git add <the-fixed-files>
   git commit
   git push
```

If you are not sure which version is right, ask the person who changed the other side. Do not use force push (`git push --force`) on a shared branch.

---

## Troubleshooting

- **`py -3.13` is not recognized:** Python 3.13 is not installed. Install it from python.org and tick "Install launcher for all users" or "Add to PATH".
- **Wrong Python version in the `.venv`:** delete the `.venv` folder and recreate it with `py -3.13 -m venv .venv`.
- **`pip install` fails with a version error:** you are probably on Python 3.14. Use 3.13.
- **Packages installed globally by mistake:** you forgot to activate the environment. Check that `(.venv)` is in your prompt.
- **Anything else:** ask in the group chat and include the full error message.