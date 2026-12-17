import os
import pyodbc
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)

def quoted(value):
    return '{' + str(value).replace('}', '}}') + '}'

def connect(autocommit=True):
    cfg = {'DRIVER': os.getenv('DB_DRIVER', 'ODBC Driver 18 for SQL Server'),
           'SERVER': os.getenv('DB_SERVER', r'.\SQLEXPRESS'),
           'DATABASE': os.getenv('DB_NAME', 'UniversityExamDB'),
           'Encrypt': 'yes', 'TrustServerCertificate': os.getenv('DB_TRUST_CERT', 'yes')}
    if os.getenv("DB_USER"):
        cfg["UID"] = os.getenv("DB_USER")
        cfg["PWD"] = os.getenv("DB_PASSWORD")
    else:
        cfg["Trusted_Connection"] = "yes"
    return pyodbc.connect(';'.join(k+'='+quoted(v) for k,v in cfg.items())+';', autocommit=autocommit, timeout=8)
