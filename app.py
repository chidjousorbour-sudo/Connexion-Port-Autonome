from flask import Flask, render_template, request, redirect, jsonify, url_for, flash
import mysql.connector
from mysql.connector import Error
from datetime import datetime
import os
from flask_mail import Mail, Message
import pandas as pd  # ajouté pour Excel



app = Flask(__name__)

app.config.update(
    MAIL_SERVER='smtp.gmail.com',
    MAIL_PORT=587,
    MAIL_USE_TLS=True,
    MAIL_USE_SSL=False,
    MAIL_USERNAME='garbamohamedseidoul@gmail.com',
    MAIL_PASSWORD='gxeglpafgqjmxufd' 
)


mail = Mail(app)
app.secret_key = "secret123"

def get_db_connection(database_name):
    try:
        return mysql.connector.connect(
            host="localhost",
            user="root",
            password="",
            database=database_name
        )
    except mysql.connector.Error as err:
        print("Erreur MySQL :", err)
        return None
    

conn1 = get_db_connection("port_drh")
conn2 = get_db_connection("port_dsi")
conn3 = get_db_connection("port_dtl")

if not conn1 or not conn2 or not conn3:
    print("Erreur de connexion au bases")

def create_bases_table_if_not_exists(conn):
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bases (
            id INT AUTO_INCREMENT PRIMARY KEY,
            identifiant INT,
            nom VARCHAR(100),
            age INT,
            infos TEXT,
            statut ENUM('a_traiter', 'traite') DEFAULT 'a_traiter'
        )
    ''')
    conn.commit()

def get_or_create_db(db_name):

    # connexion serveur mysql SANS database
    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password=""
    )

    cursor = conn.cursor()

    # créer la base si elle n'existe pas
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}`")

    conn.commit()
    conn.close()

    # reconnecter SUR la base créée
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database=db_name
    )


def get_all_databases_with_bases():

    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password=""
    )

    cursor = conn.cursor()

    cursor.execute("SHOW DATABASES")
    dbs = [d[0] for d in cursor.fetchall()]

    # enlever bases système mysql
    system_dbs = [
        "mysql",
        "information_schema",
        "performance_schema",
        "phpmyadmin",
        "sys",
        "test"
    ]

    result = [db for db in dbs if db not in system_dbs]

    conn.close()
    return result




def init_db():
    conn = get_db_connection()
    if not conn:
        print("Erreur de connexion à MySQL")
        return

    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS base (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom_base VARCHAR(100),
            valeur1 INT,
            valeur2 INT,
            valeur3 INT,
            valeur4 INT,
            statut ENUM('a_traiter','traite') DEFAULT 'a_traiter'
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS resultats_comparaison (
            id INT AUTO_INCREMENT PRIMARY KEY,
            base1 VARCHAR(100),
            base2 VARCHAR(100),
            difference TEXT,
            date_comparaison TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS donnees (
            id INT,
            nom VARCHAR(100),
            valeur INT,
            nom_base VARCHAR(100)
        )
    ''')

    conn.commit()
    conn.close()


# -------------------- ROUTE POUR NOTIFIER AVEC EXCEL --------------------
@app.route('/notifier', methods=['POST'])
def notifier():
    data = request.get_json(force=True, silent=True) or {}
    differences = data.get("differences", [])
    base1 = data.get("base1", "Base1")
    base2 = data.get("base2", "Base2")
    differences = data.get("differences", [])
    try:
        # 1️⃣ Créer le DataFrame pour Excel
        df = pd.DataFrame(differences)

        # Nom du fichier Excel temporaire
        excel_file = "notification.xlsx"
        df.to_excel(excel_file, index=False)

        # 2️⃣ Préparer le mail
        msg = Message(
            subject="Notification des différences",
            sender=app.config['MAIL_USERNAME'],
            recipients=["garbamohamedseidoul@gmail.com"],   # tu peux ajouter d'autres emails ici
            body="Bonjour,\n\nVeuillez trouver ci-joint le tableau des différences détectées.\n\nCordialement."
        )

        # 3️⃣ Attacher le fichier Excel
        with open(excel_file, "rb") as f:
            msg.attach(
                "notification.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                f.read()
            )

        # 4️⃣ Envoyer le mail
        mail.send(msg)
        print("✅ MAIL ENVOYÉ AVEC EXCEL")

        return jsonify({"status": "success", "message": f"{len(differences)} différences envoyées avec succès"})

    except Exception as e:
        print("❌ ERREUR MAIL :", e)
        return jsonify({"status": "error", "message": str(e)}), 500

# -------------------- ROUTES EXISTANTES --------------------
@app.route("/")
def index():

    bases_a_traiter = []

    conn_global = mysql.connector.connect(
        host="localhost",
        user="root",
        password=""
    )

    cursor_global = conn_global.cursor()
    cursor_global.execute("SHOW DATABASES")

    ignore = {
        "mysql",
        "information_schema",
        "performance_schema",
        "phpmyadmin",
        "test"
    }

    all_databases = [
        db[0] for db in cursor_global.fetchall()
        if db[0] not in ignore
    ]

    conn_global.close()

    # 🔥 parcourir CHAQUE base
    for db_name in all_databases:

        conn = get_db_connection(db_name)
        if not conn:
            continue

        cursor = conn.cursor(dictionary=True)

        # 🔥 récupérer TOUTES les tables
        cursor.execute("SHOW TABLES")
        tables = [list(t.values())[0] for t in cursor.fetchall()]

        for table in tables:

            # option : ignorer table "bases"
            if table == "bases":
                continue

            try:
                cursor.execute(f"SELECT * FROM `{table}`")
                rows = cursor.fetchall()

                for r in rows:
                    r["nom_base"] = db_name
                    r["table"] = table
                    bases_a_traiter.append(r)

            except:
                pass

        conn.close()

    return render_template(
        "index.html",
        bases_a_traiter=bases_a_traiter,
        all_databases=all_databases
    )



@app.route("/comparaison", methods=["GET","POST"])
def comparaison():

    differences = []
    notification = ""
    bases = get_all_databases_with_bases()

    if request.method == "POST":

        base1 = request.form.get("base1")
        base2 = request.form.get("base2")

        conn1 = get_db_connection(base1)
        conn2 = get_db_connection(base2)

        if not conn1 or not conn2:
            notification = "Erreur connexion base"
            return render_template(
                "comparaison.html",
                differences=[],
                notification=notification,
                bases=bases
            )

        cur1 = conn1.cursor(dictionary=True)
        cur2 = conn2.cursor(dictionary=True)

        # 🔴 récupérer tables des 2 bases
        cur1.execute("SHOW TABLES")
        tables1 = {list(t.values())[0] for t in cur1.fetchall()}

        cur2.execute("SHOW TABLES")
        tables2 = {list(t.values())[0] for t in cur2.fetchall()}

        # 🔥 union des tables
        all_tables = tables1 | tables2

        for table in all_tables:

            # ===== TABLE MANQUANTE =====
            if table not in tables1:
                differences.append({
                    "table": table,
                    "champs": ["TABLE MANQUANTE"],
                    "base1": {"TABLE MANQUANTE":"❌ absente"},
                    "base2": {"TABLE MANQUANTE":"✅ existe"}
                })
                continue

            if table not in tables2:
                differences.append({
                    "table": table,
                    "champs": ["TABLE MANQUANTE"],
                    "base1": {"TABLE MANQUANTE":"✅ existe"},
                    "base2": {"TABLE MANQUANTE":"❌ absente"}
                })
                continue

            # ===== COLONNES =====
            cur1.execute(f"SHOW COLUMNS FROM `{table}`")
            cols1 = {c["Field"] for c in cur1.fetchall()}

            cur2.execute(f"SHOW COLUMNS FROM `{table}`")
            cols2 = {c["Field"] for c in cur2.fetchall()}

            all_cols = cols1 | cols2

            # colonnes absentes
            for col in all_cols:
                if col not in cols1 or col not in cols2:
                    differences.append({
                        "table": table,
                        "champs":[col],
                        "base1": {col: "❌ absent" if col not in cols1 else "✅ existe"},
                        "base2": {col: "❌ absent" if col not in cols2 else "✅ existe"}
                    })

            # ===== COMPARER DONNEES =====
            try:
                # récupérer colonnes communes UNIQUEMENT
                common_cols = cols1 & cols2

                # si aucune colonne commune → pas de comparaison
                if not common_cols:
                    continue

                cur1.execute(f"SELECT * FROM `{table}`")
                rows1 = cur1.fetchall()

                cur2.execute(f"SELECT * FROM `{table}`")
                rows2 = cur2.fetchall()

                # clé principale auto (id ou employe_id)
                key = None
                for k in ["id","employe_id"]:
                    if k in common_cols:
                        key = k
                        break

                if not key:
                    continue

                d1 = {r[key]: r for r in rows1}
                d2 = {r[key]: r for r in rows2}

                all_ids = set(d1) | set(d2)

                for i in all_ids:

                    r1 = d1.get(i)
                    r2 = d2.get(i)

                    # ligne absente
                    if not r1:
                        differences.append({
                            "table": table,
                            "champs": ["LIGNE"],
                            "base1": {"LIGNE":"❌ absente"},
                            "base2": {"LIGNE":f"présente id={i}"}
                        })
                        continue

                    if not r2:
                        differences.append({
                            "table": table,
                            "champs": ["LIGNE"],
                            "base1": {"LIGNE":f"présente id={i}"},
                            "base2": {"LIGNE":"❌ absente"}
                        })
                        continue

                    # comparer SEULEMENT colonnes communes
                    champs_diff = []

                    for col in common_cols:
                        if col == key:
                            continue
                        if r1.get(col) != r2.get(col):
                            champs_diff.append(col)

                    if champs_diff:
                        differences.append({
                            "table": table,
                            "champs": champs_diff,
                            "base1": r1,
                            "base2": r2
                        })

            except:
                pass

        conn1.close()
        conn2.close()

        if not differences:
            notification = "✅ Aucune différence"
        else:
            notification = f"⚠️ {len(differences)} différences trouvées"

    return render_template(
        "comparaison.html",
        differences=differences,
        notification=notification,
        bases=bases
    )



@app.route("/ajouter", methods=["GET", "POST"])
def ajouter():

    bases_disponibles = get_all_databases_with_bases()

    if request.method == "POST":

        nom_base_select = request.form.get("nom_base_select")
        nom_base_new = request.form.get("nom_base_new")

        if nom_base_new:
            nom_base = nom_base_new
        elif nom_base_select:
            nom_base = nom_base_select
        else:
            flash("Veuillez choisir ou créer une base !", "danger")
            return redirect(url_for("ajouter"))

        nom_table = request.form.get("nom_table")
        identifiant = request.form.get("identifiant")
        nom = request.form.get("nom")
        age = request.form.get("age")
        infos = request.form.get("infos", "")

        if not nom_table or not identifiant or not nom or not age:
            flash("Veuillez remplir tous les champs obligatoires !", "danger")
            return redirect(url_for("ajouter"))

        conn = get_or_create_db(nom_base)
        if not conn:
            flash(f"Erreur connexion base '{nom_base}'", "danger")
            return redirect(url_for("ajouter"))

        cursor = conn.cursor(dictionary=True)

        # créer table bases si absent
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bases (
                id INT AUTO_INCREMENT PRIMARY KEY,
                identifiant INT,
                nom VARCHAR(100),
                age INT,
                infos TEXT,
                statut ENUM('a_traiter','traite') DEFAULT 'a_traiter'
            )
        """)

        # sécuriser nom table
        safe_table = nom_table.replace("`","")

        # vérifier existence
        cursor.execute("SHOW TABLES LIKE %s", (safe_table,))
        table_exists = cursor.fetchone()

        if not table_exists:
            cursor.execute(f"""
                CREATE TABLE `{safe_table}` (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    identifiant INT,
                    nom VARCHAR(100),
                    age INT,
                    infos TEXT
                )
            """)

        # insertion bases
        cursor.execute(
            "INSERT INTO bases (identifiant, nom, age, infos) VALUES (%s,%s,%s,%s)",
            (identifiant, nom, age, infos)
        )

        # insertion table choisie
        cursor.execute(
            f"INSERT INTO `{safe_table}` (identifiant, nom, age, infos) VALUES (%s,%s,%s,%s)",
            (identifiant, nom, age, infos)
        )

        conn.commit()
        conn.close()

        flash("✅ Ajout réussi", "success")
        return redirect(url_for("index"))

    return render_template("ajouter.html", bases=bases_disponibles)



@app.route("/liste")
def liste():
    conn = get_db_connection()
    if not conn:
        return "Erreur de connexion à MySQL", 500

    cursor = conn.cursor(dictionary=True)  # Permet d’accéder aux colonnes par nom
    cursor.execute("SELECT * FROM bases ORDER BY id DESC")
    bases = cursor.fetchall()
    conn.close()
    return render_template("liste.html", bases=bases)


# -------------------- LANCEMENT DE L'APP --------------------
if __name__ == "__main__":   
    app.run(debug=True)