"""
Flask-WTF forms.

Every state-changing operation goes through one of these, so CSRF protection
and server-side validation apply uniformly.  Client-side attributes are a
convenience only; the validators below are what actually enforce the rules.
"""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    Optional,
    ValidationError,
)

from models import User


class RegistrationForm(FlaskForm):
    """Sign Up.  Validates the email, enforces password confirmation, and
    rejects an email that is already registered."""

    full_name = StringField(
        "Full name",
        validators=[DataRequired(message="Please enter your name."), Length(min=2, max=120)],
    )
    email = StringField(
        "Email address",
        validators=[
            DataRequired(message="Please enter your email address."),
            Email(message="That does not look like a valid email address."),
            Length(max=255),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Please choose a password."),
            Length(min=8, message="Password must be at least 8 characters long."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[
            DataRequired(message="Please re-enter your password."),
            EqualTo("password", message="The two passwords do not match."),
        ],
    )
    submit = SubmitField("Create account")

    def validate_email(self, field: StringField) -> None:
        """Prevent duplicate accounts (case-insensitive)."""
        if User.find_by_email(field.data):
            raise ValidationError(
                "An account with that email address already exists. Sign in instead."
            )


class LoginForm(FlaskForm):
    """Sign In."""

    email = StringField(
        "Email address",
        validators=[
            DataRequired(message="Please enter your email address."),
            Email(message="That does not look like a valid email address."),
        ],
    )
    password = PasswordField(
        "Password", validators=[DataRequired(message="Please enter your password.")]
    )
    remember_me = BooleanField("Keep me signed in")
    submit = SubmitField("Sign in")


class LogoutForm(FlaskForm):
    """Sign Out.  Exists so that logout is a POST carrying a CSRF token,
    as the project guidelines require."""

    submit = SubmitField("Sign out")


class RunAnalysisForm(FlaskForm):
    """Dashboard 'Run Analysis' action — also a CSRF-protected POST."""

    force_refresh = BooleanField("Ignore cached results and recompute")
    submit = SubmitField("Run analysis")


class DatasetFilterForm(FlaskForm):
    """Dataset Explorer controls.  Optional fields: an empty form means
    'show the approved subset unchanged'."""

    outlet_tank = SelectField(
        "Outlet tank (comparison group)",
        choices=[("all", "Both groups"), ("1", "Tank 1 discharging"), ("2", "Tank 2 discharging")],
        default="all",
        validators=[Optional()],
    )
    page_size = SelectField(
        "Rows per page",
        choices=[("25", "25"), ("50", "50"), ("100", "100")],
        default="25",
        validators=[Optional()],
    )
    submit = SubmitField("Apply")
