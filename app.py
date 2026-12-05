"""
IND-03 Effluent Cooling Rates - Flask application entry point.

Continues the Laboratory Activity 10 structure: app.py as the entry point,
models.py for the SQLite-backed user model, forms.py for the validated
Flask-WTF forms, and a shared base.html layout.  Added for the final project:
the research routes, the protected dashboard, the dataset explorer, the
methodology page, and protected serving of the research output files.

The analysis itself lives in the analysis/ package and knows nothing about
Flask, so every number shown here comes from a pipeline run that can be
reproduced from the command line.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from werkzeug.exceptions import HTTPException

import config
from analysis.errors import DatasetError
from analysis.pipeline import DATASET_CITATION, DATASET_LICENCE, DATASET_URL, run_pipeline
from forms import (
    DatasetFilterForm,
    LoginForm,
    LogoutForm,
    RegistrationForm,
    RunAnalysisForm,
)
from models import User, db

login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to open the research dashboard."
login_manager.login_message_category = "warning"

# Results are cached in memory so that every protected page shows the same
# run.  The cache records which dataset and filter produced it, and the
# dashboard's Run analysis button regenerates it on demand.
_results_lock = threading.Lock()
_cached_results: dict | None = None
_cache_error: str | None = None


@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(User, int(user_id))


def _results_cache_path(app: Flask) -> str:
    return os.path.join(app.config["OUTPUT_TABLE_DIR"], "analysis_results.json")


def load_cached_results(app: Flask) -> dict | None:
    """Return the in-memory results, falling back to the last exported run.

    Loading from disk means a restarted server still shows results without
    re-running the pipeline, while the file itself records when it was made.
    """
    global _cached_results
    with _results_lock:
        if _cached_results is not None:
            return _cached_results
        path = _results_cache_path(app)
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    _cached_results = json.load(handle)
                    _cached_results["source"] = "cached export"
                    return _cached_results
            except (OSError, json.JSONDecodeError):
                return None
    return None


def execute_pipeline(app: Flask) -> tuple[dict | None, str | None]:
    """Run the pipeline and refresh the cache.  Returns (results, error)."""
    global _cached_results, _cache_error
    dataset_path = os.path.join(
        app.config["DATA_ORIGINAL_DIR"], app.config["DATASET_FILENAME"]
    )
    try:
        results = run_pipeline(
            dataset_path=dataset_path,
            processed_dir=app.config["DATA_PROCESSED_DIR"],
            static_output_dir=app.config["OUTPUT_STATIC_DIR"],
            animation_dir=app.config["OUTPUT_ANIMATION_DIR"],
            table_dir=app.config["OUTPUT_TABLE_DIR"],
        )
    except DatasetError as exc:
        # An expected, explainable failure: show it, do not raise a 500.
        with _results_lock:
            _cache_error = str(exc)
        return None, str(exc)
    except (OSError, MemoryError) as exc:
        with _results_lock:
            _cache_error = f"The analysis could not be completed: {exc}"
        return None, f"The analysis could not be completed: {exc}"

    results["source"] = "fresh run"
    with _results_lock:
        _cached_results = results
        _cache_error = None
    return results, None


def create_app(env_name: str | None = None) -> Flask:
    app = Flask(__name__)
    settings = config.resolve_config(env_name)
    app.config.from_object(settings)

    os.makedirs(os.path.join(app.root_path, "instance"), exist_ok=True)
    for key in (
        "DATA_PROCESSED_DIR",
        "OUTPUT_STATIC_DIR",
        "OUTPUT_ANIMATION_DIR",
        "OUTPUT_TABLE_DIR",
    ):
        os.makedirs(app.config[key], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    with app.app_context():
        db.create_all()

    register_routes(app)
    register_error_handlers(app)
    return app


# ====================================================================
#  Routes
# ====================================================================
def register_routes(app: Flask) -> None:
    @app.context_processor
    def inject_common():
        return {
            "topic_id": app.config["TOPIC_ID"],
            "topic_name": app.config["TOPIC_NAME"],
            "pillar": app.config["ENGINEERING_PILLAR"],
            "dataset_citation": DATASET_CITATION,
            "dataset_licence": DATASET_LICENCE,
            "dataset_url": DATASET_URL,
            "logout_form": LogoutForm(),
            "current_year": datetime.now(timezone.utc).year,
        }

    # ---------------------------------------------------------- public
    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = RegistrationForm()
        if form.validate_on_submit():
            user = User(
                full_name=form.full_name.data.strip(),
                email=User.normalize_email(form.email.data),
            )
            user.set_password(form.password.data)
            db.session.add(user)
            try:
                db.session.commit()
            except Exception:
                # A duplicate that slipped past validation (a race between two
                # submissions) still must not produce an exception page.
                db.session.rollback()
                flash(
                    "That email address could not be registered. It may "
                    "already be in use.",
                    "error",
                )
                return render_template("register.html", form=form), 400
            flash("Account created. You can sign in now.", "success")
            return redirect(url_for("login"))
        if form.errors:
            flash("Please correct the highlighted fields.", "error")
        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = LoginForm()
        if form.validate_on_submit():
            user = User.find_by_email(form.email.data)
            if user is None or not user.check_password(form.password.data):
                # Deliberately the same message either way, so the form does
                # not reveal which email addresses are registered.
                flash("Incorrect email address or password.", "error")
                return render_template("login.html", form=form), 401
            login_user(user, remember=form.remember_me.data)
            user.last_login_at = datetime.now(timezone.utc)
            db.session.commit()
            flash(f"Signed in as {user.email}.", "success")
            destination = request.args.get("next")
            if not destination or not destination.startswith("/"):
                destination = url_for("dashboard")
            return redirect(destination)
        if form.errors:
            flash("Please correct the highlighted fields.", "error")
        return render_template("login.html", form=form)

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        """POST only, with a CSRF token, as the guidelines require."""
        form = LogoutForm()
        if not form.validate_on_submit():
            abort(400)
        logout_user()
        return redirect(url_for("logout_confirmation"))

    @app.route("/signed-out")
    def logout_confirmation():
        """Animated confirmation page shown after the session has ended."""
        return render_template("logout.html")

    # ------------------------------------------------------- protected
    @app.route("/dashboard", methods=["GET", "POST"])
    @login_required
    def dashboard():
        form = RunAnalysisForm()
        error = None
        if form.validate_on_submit():
            results, error = execute_pipeline(app)
            if error:
                flash(error, "error")
            else:
                flash(
                    "Analysis complete in "
                    f"{results['timings']['total_s']:.2f} seconds. "
                    f"{results['cleaning_summary']['phases_analysed']:,} "
                    "discharge phases analysed.",
                    "success",
                )
            return redirect(url_for("dashboard"))

        results = load_cached_results(app)
        return render_template(
            "dashboard.html", results=results, form=form, error=error or _cache_error
        )

    @app.route("/dataset", methods=["GET", "POST"])
    @login_required
    def dataset_explorer():
        form = DatasetFilterForm(request.args, meta={"csrf": False})
        results = load_cached_results(app)
        rows: list[dict] = []
        columns: list[str] = []
        page = max(1, request.args.get("page", default=1, type=int))
        page_size = int(form.page_size.data or 25)
        total = 0

        if results:
            columns = results["preview"]["columns"]
            rows = results["preview"]["rows"]
            selected = form.outlet_tank.data or "all"
            if selected in {"1", "2"}:
                rows = [r for r in rows if str(r.get("outlet_tank")) == selected]
            total = len(rows)
            start = (page - 1) * page_size
            rows = rows[start : start + page_size]

        page_count = max(1, (total + page_size - 1) // page_size) if total else 1
        return render_template(
            "dataset.html",
            results=results,
            form=form,
            rows=rows,
            columns=columns,
            page=min(page, page_count),
            page_count=page_count,
            total=total,
        )

    @app.route("/methodology")
    @login_required
    def methodology():
        return render_template("methodology.html", results=load_cached_results(app))

    @app.route("/api/results")
    @login_required
    def api_results():
        """Protected data endpoint, for checking the dashboard against JSON."""
        results = load_cached_results(app)
        if results is None:
            return jsonify({"error": "No analysis has been run yet."}), 404
        return jsonify(results)

    # --- Protected research output files ------------------------------
    # These are NOT in the public static folder.  An unauthenticated request
    # for a figure, an animation or an exported table is redirected to sign in.
    @app.route("/research/figure/<path:filename>")
    @login_required
    def research_figure(filename: str):
        return send_from_directory(app.config["OUTPUT_STATIC_DIR"], filename)

    @app.route("/research/animation/<path:filename>")
    @login_required
    def research_animation(filename: str):
        return send_from_directory(app.config["OUTPUT_ANIMATION_DIR"], filename)

    @app.route("/research/table/<path:filename>")
    @login_required
    def research_table(filename: str):
        return send_from_directory(
            app.config["OUTPUT_TABLE_DIR"], filename, as_attachment=True
        )

    @app.route("/research/data/<path:filename>")
    @login_required
    def research_data(filename: str):
        return send_from_directory(
            app.config["DATA_PROCESSED_DIR"], filename, as_attachment=True
        )


def register_error_handlers(app: Flask) -> None:
    """Readable pages instead of stack traces, for the errors a user can hit."""

    @app.errorhandler(400)
    def bad_request(error):
        return render_template(
            "error.html",
            code=400,
            title="Bad request",
            message="That request could not be processed. If you were signing "
            "out, please try the Sign out button again.",
        ), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template(
            "error.html",
            code=403,
            title="Not permitted",
            message="You do not have access to that resource.",
        ), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template(
            "error.html",
            code=404,
            title="Page not found",
            message="That page does not exist. Use the navigation to continue.",
        ), 404

    @app.errorhandler(DatasetError)
    def dataset_error(error):
        return render_template(
            "error.html",
            code=422,
            title="The analysis could not be completed",
            message=str(error),
        ), 422

    @app.errorhandler(Exception)
    def unexpected(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.exception("Unhandled error")
        return render_template(
            "error.html",
            code=500,
            title="Something went wrong",
            message="An unexpected error occurred. The details were written to "
            "the server log.",
        ), 500


app = create_app()


if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", False), port=5000)
