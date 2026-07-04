from flask import Flask, render_template, request, redirect, url_for, flash
from datetime import date, timedelta
from db import init_db, get_db, get_statut

app = Flask(__name__)
app.secret_key = "submanager_s3cr3t_2024"


@app.context_processor
def inject_globals():
    return {
        "today_str": date.today().strftime("%d/%m/%Y"),
        "today_iso": date.today().isoformat(),
    }


# ─── DASHBOARD ────────────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    with get_db() as db:
        rows = db.execute("""
            SELECT a.id, a.date_fin, a.retrait_confirme,
                   u.nom AS client_nom, u.contact,
                   f.nom_groupe, f.type_plateforme
            FROM abonnements a
            JOIN utilisateurs u ON a.user_id  = u.id
            JOIN familles     f ON a.famille_id = f.id
        """).fetchall()

    stats = {"actif": 0, "relance": 0, "expire": 0, "retire": 0}
    actions = []

    for r in rows:
        st = get_statut(r["date_fin"], r["retrait_confirme"])
        stats[st] += 1
        if st in ("relance", "expire"):
            actions.append({**dict(r), "statut": st})

    actions.sort(key=lambda x: (x["statut"] == "relance", x["date_fin"]))
    return render_template("dashboard.html", stats=stats, actions=actions)


# ─── CLIENTS ──────────────────────────────────────────────────────────────────

@app.route("/clients")
def clients():
    with get_db() as db:
        clients_list = db.execute("""
            SELECT u.*,
                   COUNT(CASE WHEN a.retrait_confirme = 0 THEN 1 END) AS nb_actifs
            FROM utilisateurs u
            LEFT JOIN abonnements a ON u.id = a.user_id
            GROUP BY u.id
            ORDER BY u.nom
        """).fetchall()
    return render_template("clients.html", clients=clients_list)


@app.route("/clients/ajouter", methods=["GET", "POST"])
def ajouter_client():
    if request.method == "POST":
        nom = request.form["nom"].strip()
        contact = request.form["contact"].strip()
        if not nom or not contact:
            flash("Nom et contact sont obligatoires.", "danger")
        else:
            with get_db() as db:
                db.execute("INSERT INTO utilisateurs (nom, contact) VALUES (?,?)", (nom, contact))
            flash(f"Client « {nom} » ajouté.", "success")
            return redirect(url_for("clients"))
    return render_template("client_form.html", client=None, action="Ajouter")


@app.route("/clients/<int:id>/modifier", methods=["GET", "POST"])
def modifier_client(id):
    with get_db() as db:
        client = db.execute("SELECT * FROM utilisateurs WHERE id=?", (id,)).fetchone()
        if not client:
            flash("Client introuvable.", "danger")
            return redirect(url_for("clients"))
        if request.method == "POST":
            nom = request.form["nom"].strip()
            contact = request.form["contact"].strip()
            db.execute("UPDATE utilisateurs SET nom=?, contact=? WHERE id=?", (nom, contact, id))
            flash("Client modifié.", "success")
            return redirect(url_for("clients"))
    return render_template("client_form.html", client=client, action="Modifier")


@app.route("/clients/<int:id>/supprimer", methods=["POST"])
def supprimer_client(id):
    with get_db() as db:
        nb = db.execute(
            "SELECT COUNT(*) AS n FROM abonnements WHERE user_id=?", (id,)
        ).fetchone()["n"]
        if nb > 0:
            flash(f"Impossible : {nb} abonnement(s) lié(s) à ce client.", "danger")
            return redirect(url_for("clients"))
        db.execute("DELETE FROM utilisateurs WHERE id=?", (id,))
    flash("Client supprimé.", "warning")
    return redirect(url_for("clients"))


# ─── FAMILLES ─────────────────────────────────────────────────────────────────

@app.route("/familles")
def familles():
    with get_db() as db:
        familles_list = db.execute("""
            SELECT f.*,
                   COUNT(CASE WHEN a.retrait_confirme = 0 THEN 1 END) AS places_occupees
            FROM familles f
            LEFT JOIN abonnements a ON f.id = a.famille_id
            GROUP BY f.id
            ORDER BY f.type_plateforme, f.nom_groupe
        """).fetchall()
    return render_template("familles.html", familles=familles_list)


@app.route("/familles/ajouter", methods=["GET", "POST"])
def ajouter_famille():
    if request.method == "POST":
        nom = request.form["nom_groupe"].strip()
        plateforme = request.form["type_plateforme"]
        places_max = int(request.form.get("places_max", 5))
        compte = request.form.get("compte_gestionnaire", "").strip()
        with get_db() as db:
            db.execute(
                "INSERT INTO familles (nom_groupe, type_plateforme, places_max, compte_gestionnaire) VALUES (?,?,?,?)",
                (nom, plateforme, places_max, compte),
            )
        flash(f"Famille « {nom} » créée.", "success")
        return redirect(url_for("familles"))
    return render_template("famille_form.html", famille=None, action="Créer")


@app.route("/familles/<int:id>/modifier", methods=["GET", "POST"])
def modifier_famille(id):
    with get_db() as db:
        famille = db.execute("SELECT * FROM familles WHERE id=?", (id,)).fetchone()
        if not famille:
            flash("Famille introuvable.", "danger")
            return redirect(url_for("familles"))
        if request.method == "POST":
            nom = request.form["nom_groupe"].strip()
            plateforme = request.form["type_plateforme"]
            places_max = int(request.form.get("places_max", 5))
            compte = request.form.get("compte_gestionnaire", "").strip()
            db.execute(
                "UPDATE familles SET nom_groupe=?, type_plateforme=?, places_max=?, compte_gestionnaire=? WHERE id=?",
                (nom, plateforme, places_max, compte, id),
            )
            flash("Famille modifiée.", "success")
            return redirect(url_for("familles"))
    return render_template("famille_form.html", famille=famille, action="Modifier")


@app.route("/familles/<int:id>/supprimer", methods=["POST"])
def supprimer_famille(id):
    with get_db() as db:
        nb = db.execute(
            "SELECT COUNT(*) AS n FROM abonnements WHERE famille_id=?", (id,)
        ).fetchone()["n"]
        if nb > 0:
            flash(f"Impossible : {nb} abonnement(s) lié(s) à cette famille.", "danger")
            return redirect(url_for("familles"))
        db.execute("DELETE FROM familles WHERE id=?", (id,))
    flash("Famille supprimée.", "warning")
    return redirect(url_for("familles"))


# ─── ABONNEMENTS ──────────────────────────────────────────────────────────────

@app.route("/abonnements")
def abonnements():
    filtre    = request.args.get("filtre", "tous")
    client_id = request.args.get("client_id", None, type=int)

    with get_db() as db:
        rows = db.execute("""
            SELECT a.*, u.nom AS client_nom, u.contact,
                   f.nom_groupe, f.type_plateforme
            FROM abonnements a
            JOIN utilisateurs u ON a.user_id    = u.id
            JOIN familles     f ON a.famille_id = f.id
            ORDER BY a.date_fin ASC
        """).fetchall()
        client_filtre = db.execute(
            "SELECT nom FROM utilisateurs WHERE id=?", (client_id,)
        ).fetchone() if client_id else None

    result = []
    for r in rows:
        d = dict(r)
        d["statut"] = get_statut(r["date_fin"], r["retrait_confirme"])
        result.append(d)

    if client_id:
        result = [r for r in result if r["user_id"] == client_id]
    if filtre != "tous":
        result = [r for r in result if r["statut"] == filtre]

    return render_template(
        "abonnements.html",
        abonnements=result,
        filtre=filtre,
        client_id=client_id,
        client_filtre=client_filtre,
    )


@app.route("/abonnements/ajouter", methods=["GET", "POST"])
def ajouter_abonnement():
    preselect_client = request.args.get("client_id", None, type=int)

    with get_db() as db:
        clients_list = db.execute("SELECT * FROM utilisateurs ORDER BY nom").fetchall()
        familles_list = db.execute("""
            SELECT f.*,
                   COUNT(CASE WHEN a.retrait_confirme = 0 THEN 1 END) AS places_occupees
            FROM familles f
            LEFT JOIN abonnements a ON f.id = a.famille_id
            GROUP BY f.id
            ORDER BY f.type_plateforme, f.nom_groupe
        """).fetchall()

        if request.method == "POST":
            user_id    = int(request.form["user_id"])
            famille_id = int(request.form["famille_id"])
            date_debut = request.form["date_debut"]
            duree      = int(request.form.get("duree", 30))
            date_fin   = (date.fromisoformat(date_debut) + timedelta(days=duree)).isoformat()

            famille  = db.execute("SELECT * FROM familles WHERE id=?", (famille_id,)).fetchone()
            occupees = db.execute(
                "SELECT COUNT(*) AS n FROM abonnements WHERE famille_id=? AND retrait_confirme=0",
                (famille_id,),
            ).fetchone()["n"]

            if occupees >= famille["places_max"]:
                flash(
                    f"Famille pleine ({occupees}/{famille['places_max']} places occupées).",
                    "danger",
                )
            else:
                db.execute(
                    "INSERT INTO abonnements (user_id, famille_id, date_debut, date_fin) VALUES (?,?,?,?)",
                    (user_id, famille_id, date_debut, date_fin),
                )
                flash("Abonnement créé.", "success")
                return redirect(url_for("abonnements", client_id=user_id))

    return render_template(
        "abonnement_form.html",
        clients=clients_list,
        familles=familles_list,
        preselect_client=preselect_client,
    )


@app.route("/abonnements/<int:id>/confirmer", methods=["POST"])
def confirmer_retrait(id):
    with get_db() as db:
        db.execute("UPDATE abonnements SET retrait_confirme=1 WHERE id=?", (id,))
    flash("Retrait confirmé — place libérée.", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/abonnements/<int:id>/renouveler", methods=["POST"])
def renouveler(id):
    duree    = int(request.form.get("duree", 30))
    new_debut = date.today().isoformat()
    new_fin   = (date.today() + timedelta(days=duree)).isoformat()
    with get_db() as db:
        db.execute(
            "UPDATE abonnements SET date_debut=?, date_fin=?, retrait_confirme=0 WHERE id=?",
            (new_debut, new_fin, id),
        )
    flash(f"Abonnement renouvelé pour {duree} jours.", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/abonnements/<int:id>/supprimer", methods=["POST"])
def supprimer_abonnement(id):
    with get_db() as db:
        db.execute("DELETE FROM abonnements WHERE id=?", (id,))
    flash("Abonnement supprimé.", "warning")
    return redirect(url_for("abonnements"))


if __name__ == "__main__":
    init_db()
    print("\n  SubManager V1.0 démarré → http://127.0.0.1:5000\n")
    app.run(debug=True, port=5000)
