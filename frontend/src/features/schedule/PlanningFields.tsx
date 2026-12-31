import { Switch } from "../../components/ui";

import { PRIORITIES } from "../../lib/tasks";

type Props = {
  fixed: boolean;
  priority: number;
  setFixed: (value: boolean) => void;
  setPriority: (value: number) => void;
};

export function PlanningFields({ fixed, priority, setFixed, setPriority }: Props) {
  return <>
    <label className="field">
      <span>Priority</span>
      <select value={priority} onChange={e => setPriority(Number(e.target.value))}>
        {PRIORITIES.map(({ label, value }) => <option key={label} value={value}>{label}</option>)}
      </select>
    </label>
    <Switch title="Fixed appointment" checked={fixed} onChange={setFixed}
      hint={fixed ? "Keep this exact time. Conflicts must be resolved." : "Flexible · review a free time before saving."} />
  </>;
}
