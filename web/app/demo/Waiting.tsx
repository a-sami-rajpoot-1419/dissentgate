import { Button } from "@/components/Button";
import { GateLoader } from "@/components/GateLoader";
import { Notice } from "@/components/Notice";

type Props = { problem?: string | undefined; slow: boolean; onRetry: () => void };

export function Waiting({ problem, slow, onRetry }: Props) {
  if (problem)
    return (
      <Notice problem>
        <p>{problem}</p>
        <Button look="line" onClick={onRetry}>
          Try again
        </Button>
      </Notice>
    );
  return <GateLoader>{slow ? "Waking the model up. This can take up to a minute." : "Asking the gate"}</GateLoader>;
}
