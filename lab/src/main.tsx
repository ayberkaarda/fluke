import { connect } from "./engine/client.ts";
import { start } from "./start.tsx";

/** Set while the site is built. Without the file a request for it would only be an error. */
declare const FORECAST_IS_PUBLISHED: boolean;

start(connect, FORECAST_IS_PUBLISHED);
