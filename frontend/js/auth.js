
// Replace this with your actual Neon Auth URL.
// Example format: https://your-auth-host/your-database/auth

const NEON_AUTH_BASE_URL = "https://ep-holy-union-bizls9z8.neonauth.c-5.ap-southeast-1.aws.neon.tech/neondb/auth";

const message = document.getElementById("authMessage");

function showMessage(text, type) {
    message.textContent = text;
    message.className = `auth-message ${type}`;
}

async function neonAuth(endpoint, data = {}) {
    if (NEON_AUTH_BASE_URL.includes("PASTE_YOUR")) {
        throw new Error("Please configure your Neon Auth URL in auth.js first.");
    }

    const response = await fetch(
        `${NEON_AUTH_BASE_URL.replace(/\/$/, "")}/${endpoint}`,
        {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(data)
        }
    );

    const result = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            result.message ||
            result.error ||
            "Authentication failed. Please try again."
        );
    }

    return result;
}

// Registration
const registerForm = document.getElementById("registerForm");

if (registerForm) {
    registerForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const name = document.getElementById("name").value.trim();
        const email = document.getElementById("email").value.trim();
        const password = document.getElementById("password").value;
        const confirmPassword =
            document.getElementById("confirmPassword").value;

        const button = document.getElementById("registerButton");

        if (password.length < 8) {
            showMessage("Password must contain at least 8 characters.", "error");
            return;
        }

        if (password !== confirmPassword) {
            showMessage("Passwords do not match.", "error");
            return;
        }

        if (!document.getElementById("terms").checked) {
            showMessage("Please accept the terms to continue.", "error");
            return;
        }

        button.disabled = true;
        button.textContent = "Creating account...";

        try {
            const result = await neonAuth("sign-up/email", {
                name,
                email,
                password,
                callbackURL: window.location.origin + "/login.html"
            });

            if (result.token || result.session) {
                window.location.href = "dashboard.html";
            } else {
                showMessage(
                    "Registration submitted. Check your email if verification is required.",
                    "success"
                );
            }

        } catch (error) {
            showMessage(error.message, "error");
        } finally {
            button.disabled = false;
            button.textContent = "Create Account →";
        }
    });
}

// Login
const loginForm = document.getElementById("loginForm");

if (loginForm) {
    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const email = document.getElementById("email").value.trim();
        const password = document.getElementById("password").value;

        const button = document.getElementById("loginButton");

        button.disabled = true;
        button.textContent = "Logging in...";

        try {
            await neonAuth("sign-in/email", {
                email,
                password
            });

            window.location.href = "dashboard.html";

        } catch (error) {
            showMessage(error.message, "error");
        } finally {
            button.disabled = false;
            button.textContent = "Log In →";
        }
    });
}
