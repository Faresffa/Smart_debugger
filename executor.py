import subprocess
import os

project_path = r"../Test bug"
script_name = "bug.py"
env_name = "data_env_bug"

def run_script(command):

    result = subprocess.run(
        command,
        capture_output=True,
        text=True
    )
    return result.stdout, result.stderr


interpeter = os.path.join(project_path, env_name, "Scripts", "python.exe")
script_path = os.path.join(project_path, script_name)
command = [interpeter, script_path]

stdout, stderr = run_script(command)
print(stdout, stderr)