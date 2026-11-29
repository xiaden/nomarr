import { LICENSES } from "@/copy/settings";
import { Card, CardTitle } from "@/ui/Card";

export function Licences() {
  return (
    <Card>
      <CardTitle>Licences</CardTitle>
      <dl className="space-y-3 text-sm">
        {LICENSES.map((entry) => (
          <div key={entry.title}>
            <dt className="text-text">{entry.title}</dt>
            <dd className="text-muted">{entry.body}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
