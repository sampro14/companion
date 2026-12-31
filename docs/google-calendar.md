# Connecting Google Calendar

The app works without this. Until it is set up, the connect button is hidden and everyone uses the built-in sample calendar.

## Set up

1. In the [Google Cloud console](https://console.cloud.google.com/), create a project and enable the **Google Calendar API**.
2. Configure the OAuth consent screen: choose **External**, add the scope `https://www.googleapis.com/auth/calendar.events`, and add your own address as a test user.
3. Create an OAuth client ID of type **Web application** with this redirect URI:

   ```
   http://localhost:3000/api/v1/google/callback
   ```

   For a deployed app, use its public address instead of `http://localhost:3000`, and set `COMPANION_PUBLIC_URL` to match.
4. Put the values in `.env` and run `make up`:

   ```sh
   COMPANION_GOOGLE_CLIENT_ID=...
   COMPANION_GOOGLE_CLIENT_SECRET=...
   COMPANION_SECRET_KEY=...   # openssl rand -hex 32
   ```

## Limits to know about

- While the Google project is in testing mode, only listed test users can connect, and Google ends access after 7 days. The app then asks people to reconnect. Opening it to everyone requires Google's verification.
- It syncs the next 60 days of timed events on the primary calendar. All-day events are left out.
- Moving an event does not email its guests, but Google updates the event on their calendars.
- With the Gemini proposer, upcoming event titles and times are sent to the Gemini API with each message.
