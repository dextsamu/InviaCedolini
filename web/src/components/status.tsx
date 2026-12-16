import type {CSSProperties} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {HStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import type {ResultState} from '../api';

/** Delivery state of one payslip: quiet dot for the common states, solid badge for failures. */
export function ResultStatus({stato, hasEmail}: {stato: ResultState; hasEmail: boolean}) {
  if (stato === 'ERRORE') return <Badge variant="error" label="Errore" />;
  if (stato === 'NO EMAIL' || !hasEmail) return <Badge variant="warning" label="Senza email" />;
  if (stato === 'OK') return <StatusText variant="success" label="Inviata" />;
  return <StatusText variant="neutral" label="Da inviare" />;
}

export function StatusText({variant, label}: {variant: 'success' | 'warning' | 'error' | 'accent' | 'neutral'; label: string}) {
  return (
    <HStack gap={1.5} vAlign="center">
      <StatusDot variant={variant} label={label} />
      <Text>{label}</Text>
    </HStack>
  );
}

/** Multi-line plain text rendered line by line (no raw elements). */
export function MultilineText({text, color}: {text: string; color?: 'primary' | 'secondary'}) {
  return (
    <>
      {text.split('\n').map((line, i) => (
        <Text key={i} display="block" color={color}>
          {line || ' '}
        </Text>
      ))}
    </>
  );
}

/** Footer zones from the form-wizard template: equal flex basis keeps the counter centred. */
export const footerZone: CSSProperties = {flexBasis: 0};
export const footerActionsZone: CSSProperties = {flexBasis: 0, minWidth: 'fit-content'};
