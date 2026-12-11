# EDI Frontend

React + Vite frontend for the EDI authentication flow.

## Run

```bash
npm install
npm run dev
```

Copy `.env.example` to `.env` and set:

```env
VITE_API_URL=http://127.0.0.1:8001
```

## Routes

- `/create-account` — new user registration
- `/login` — existing user login
- `/verify-otp` — shared OTP screen for both flows
- `/complete-profile` — shown when backend says profile is incomplete
- `/dashboard` — personalized dashboard

## Backend endpoints expected

```text
POST /auth/register
POST /auth/login
POST /auth/verify-otp
POST /auth/resend-otp
```

The OTP verification response should ideally contain:

```json
{
  "success": true,
  "token": "JWT_TOKEN",
  "user": {
    "id": "123",
    "email": "student@example.com",
    "profileCompleted": false
  }
}
```

If `profileCompleted` is false, the frontend routes to `/complete-profile`.
If true, it routes directly to `/dashboard`.

API calls are isolated in `src/services/authService.js`, so connecting a Node/Express, Django, FastAPI, Spring, or other backend only requires changing the API URL and endpoint contract there.
