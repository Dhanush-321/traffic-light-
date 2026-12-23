# Rules

## Code
- One FastAPI app. No microservices or Docker.
- Type hints and Pydantic models for all API data.
- Keep business logic out of route functions.
- Do not add a library without saying why.

## Security and privacy
- Secrets go in `.env`, which is in `.gitignore`. Commit only `.env.example`.
- The Supabase service key and Gemini key stay in the backend.
- Never hardcode the staff key in frontend code; staff type it in.
- Validate file type and size on the server.
- Ask users not to photograph faces or number plates.

## Safety
- Never discard a report because AI failed or rejected it.
- Staff can always override AI priority.
- Simulated data must be labelled as simulated.
- Mock AI mode must be visible on screen.

## UI
- Mobile-first report form.
- Show priority as text as well as colour.
- Show clear loading and error messages.
