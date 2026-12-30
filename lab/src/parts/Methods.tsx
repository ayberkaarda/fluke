import type { Judgement, Method, MethodName } from "../engine/api.ts";
import { useWords } from "../lab/context.tsx";

const ORDER: readonly MethodName[] = [
  "reality check",
  "deflated Sharpe ratio",
  "probability of overfitting",
  "new data",
];
const KEYS = {
  "reality check": "methods.reality",
  "deflated Sharpe ratio": "methods.deflated",
  "probability of overfitting": "methods.overfit",
  "new data": "methods.fresh",
} as const;

interface Row {
  readonly name: MethodName;
  readonly method: Method | null;
}

/** The overfitting row stays when it has no value, and says why. */
export function rowsOf(judgement: Judgement): readonly Row[] {
  return ORDER.map((name) => ({ name, method: judgement.methods.find((method) => method.name === name) ?? null })).filter(
    (row) => row.method !== null || row.name === "probability of overfitting",
  );
}

/** The deflated ratio is shown as its paper does. The engine gives 1 minus it. */
function useFigures() {
  const { dec } = useWords();
  return (method: Method) => {
    const turned = method.name === "deflated Sharpe ratio";
    return {
      value: dec(turned ? 1 - method.value : method.value, 3),
      luck: `${turned ? "<" : ">"} ${dec(turned ? 1 - method.threshold : method.threshold)}`,
    };
  };
}

interface Props {
  readonly judgement: Judgement;
}

/** The methods that decide, with their values. It stands beside every verdict. */
export function Deciders({ judgement }: Props) {
  const { t, dec } = useWords();
  return (
    <section className="deciders" aria-label={t("decide.title")}>
      <dl>
        {judgement.methods
          .filter((method) => method.decides)
          .map((method) => {
            const turned = method.name === "deflated Sharpe ratio";
            const [value, limit] = turned
              ? [1 - method.value, 1 - method.threshold]
              : [method.value, method.threshold];
            return (
              <div key={method.name}>
                <dt>{t(KEYS[method.name])}</dt>
                <dd>
                  <b className="num">{dec(value, 3)}</b> {t(method.againstLuck ? "says.beyond" : "says.luck")}
                  <small>
                    {t(turned ? "decide.under" : "decide.over", {
                      x: dec(limit),
                    })}
                  </small>
                </dd>
              </div>
            );
          })}
      </dl>
    </section>
  );
}

/** Name, value and limit. For "The numbers behind it". */
export function MethodsTable({ judgement }: Props) {
  const { t } = useWords();
  const figures = useFigures();
  return (
    <div className="tablebox">
      <table>
        <caption>{t("methods.title")}</caption>
        <thead>
          <tr>
            <td />
            <th scope="col">{t("methods.value")}</th>
            <th scope="col">{t("methods.if")}</th>
          </tr>
        </thead>
        <tbody>
          {rowsOf(judgement).map(({ name, method }) => {
            const shown = method === null ? null : figures(method);
            return (
              <tr key={name}>
                <th scope="row">
                  {t(KEYS[name])}
                  {method?.decides === false && <small className="aside">{t("methods.shownOnly")}</small>}
                </th>
                <td>{shown?.value ?? t(judgement.trials < 10 ? "methods.tooFew" : "methods.notBest")}</td>
                <td>{shown?.luck ?? "\u2013"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Name, question, value and what it says. For the state in which the methods disagree. */
export function MethodsCard({ judgement }: Props) {
  const { t, num } = useWords();
  const figures = useFigures();
  return (
    <div className="card">
      <h2>{t("methods.title")}</h2>
      <table className="says">
        <thead>
          <tr>
            <th scope="col">{t("methods.method")}</th>
            <th scope="col">{t("methods.value")}</th>
            <th scope="col">{t("methods.says")}</th>
          </tr>
        </thead>
        <tbody>
          {rowsOf(judgement).map(({ name, method }) => (
            <tr key={name}>
              <th scope="row">
                <b>{t(KEYS[name])}</b>
                <br />
                {t(`${KEYS[name]}Text`, { n: num(judgement.trials) })}
              </th>
              <td>
                {method === null
                  ? t(judgement.trials < 10 ? "methods.tooFew" : "methods.notBest")
                  : figures(method).value}
              </td>
              <td>
                {method === null ? (
                  judgement.trials < 10 ? t("methods.tooFewText") : "\u2013"
                ) : (
                  <>
                    <b>{t(method.againstLuck ? "says.beyond" : "says.luck")}</b>
                    {!method.decides && <small className="aside">{t("methods.shownOnly")}</small>}
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
