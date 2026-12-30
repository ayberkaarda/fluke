import type { Engine } from "./engine/api.ts";

interface Client {
  readonly connect: () => Engine | Promise<Engine>;
}

/** Empty as long as the engine is not part of the page. */
const found = import.meta.glob<Client>("./engine/client.ts", { eager: true });

/** Start the engine in its worker. Without it the page says that it cannot calculate. */
export function connect(): Engine | Promise<Engine> {
  const client = found["./engine/client.ts"];
  if (client === undefined) throw new Error("The engine is not part of this page");
  return client.connect();
}
