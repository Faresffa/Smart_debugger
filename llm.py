import os
from dotenv import load_dotenv
from groq import Groq
from system_prompt import SYSTEM_PROMPT
from executor import run_script

load_dotenv(".env")

def agent_debugger(code_source: str, stdout: str, stderr: str):

    api_key = os.getenv("GROQ_API_KEY")
    if api_key is None:
        raise ValueError("❌ GROQ_API_KEY n'est pas trouvée dans .env")

    client = Groq(api_key=api_key)
    USER_PROMPT = f"""
Voici un code Python et l’erreur rencontrée.

<<<CODE>>>
{code_source}
<<<CODE FIN>>>

Voici la sortie standard (stdout) :

<<<STDOUT>>>
{stdout}
<<<STDOUT FIN>>>

Voici l’erreur rencontrée (stderr / traceback) :

<<<STDERR>>>
{stderr}
<<<STDERR FIN>>>

Merci de répondre uniquement au format JSON strict, sans texte additionnel.
Exemple : {{
    delete_line : numéro de ligne à supprimer 

    add_before ou add_after : numéro de ligne autour duquel insérer 

    new_line : la ligne de code à insérer 

    replacement : remplacement direct d’une ligne 

    explanation : texte descriptif de l'erreur court sans impact fonctionnel
}}
"""


    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT},
        ],
        temperature=0,
        response_format={"type": "json_object"}
    )
    return(response.choices[0].message.content)

# if __name__ == "__main__":
#     command = ["python.exe", "../Test bug/bug.py"]
#     stdout, stderr = run_script(command)
#     print(agent_debugger(stdout, stderr))
