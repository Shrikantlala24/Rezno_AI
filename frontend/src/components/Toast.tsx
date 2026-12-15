import { AnimatedToastStack } from "@/components/motion/animated-toast-stack";
import { useApp } from "../store";

/** App-wide toasts, rendered with beUI's morphing toast island. */
export function Toasts() {
  const toasts = useApp((s) => s.toasts);
  const dismiss = useApp((s) => s.dismissToast);
  return (
    <AnimatedToastStack
      toasts={toasts}
      onDismiss={dismiss}
      position="bottom-center"
      maxVisible={3}
      sound={false}
    />
  );
}
