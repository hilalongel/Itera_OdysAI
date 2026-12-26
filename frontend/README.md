# OdysAI web client

The React client lets travelers set preferences, revise a proposed itinerary in chat and reopen saved trips. Follow the [project setup](../README.md) to start the FastAPI service first.

## Local development

Run the following commands in `frontend/` with Node.js 22 and Yarn Classic 1.22.22.

```bash
cp -n .env.example .env
yarn install --frozen-lockfile
yarn start
```

The development server opens at [localhost:3000](http://localhost:3000). Set `REACT_APP_BACKEND_URL` to the backend origin, such as `http://localhost:8000`. The [API client](src/lib/api.js) appends `/api` and sends the session cookie on requests. Keep model keys and signing secrets in the backend.

## Where to start reading

- [Dashboard](src/pages/Dashboard.jsx) coordinates trip preferences, chat messages and the itinerary view.
- [Itinerary hook](src/hooks/useItineraries.js) handles loading, saving and deleting trips.
- [Auth context](src/context/AuthContext.jsx) manages the signed-in user.
- [Itinerary view](src/components/ItineraryView.jsx) renders days and activities.

## Build

Run `yarn build` to generate the production bundle in `build/`. Set the intended API origin before building. If a session disappears after sign-in, check that the browser and API use the same local hostname and that the backend allows the browser's exact origin.
