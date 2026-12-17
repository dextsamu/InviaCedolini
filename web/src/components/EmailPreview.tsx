import {useEffect, useState, type CSSProperties} from 'react';
import {AspectRatio} from '@astryxdesign/core/AspectRatio';
import {Card} from '@astryxdesign/core/Card';
import {Divider} from '@astryxdesign/core/Divider';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Text} from '@astryxdesign/core/Text';
import {api, errorMessage} from '../api';

// Fills the AspectRatio box; the email scrolls inside the frame.
const frameStyle: CSSProperties = {display: 'block', width: '100%', height: '100%', border: 0};

/**
 * The email exactly as the server composes it (saved settings, logo inlined).
 * Astryx has no iframe/embed component, so this raw <iframe> is the one exception to the
 * "Astryx only" rule: sandbox="" blocks scripts, forms and navigation from the email HTML.
 */
export function EmailPreview({
  batchId,
  cf,
  docType,
  refreshKey,
  ratio = 4 / 5,
  caption,
}: {
  batchId?: string;
  cf?: string;
  docType?: string;
  refreshKey?: unknown;
  ratio?: number;
  caption?: string;
}) {
  const [data, setData] = useState<{subject: string; html: string} | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isCurrent = true;
    api.emailPreview({batch_id: batchId, cf, doc_type: docType}).then(
      d => {
        if (isCurrent) {
          setData(d);
          setError(null);
        }
      },
      e => isCurrent && setError(errorMessage(e)),
    );
    return () => {
      isCurrent = false;
    };
  }, [batchId, cf, docType, refreshKey]);

  return (
    <Card padding={0}>
      <VStack gap={0}>
        <VStack gap={0.5} padding={3}>
          <HStack gap={2} vAlign="center">
            <Text type="supporting" color="secondary">Oggetto</Text>
            <StackItem size="fill">
              <Text weight="semibold" maxLines={1}>{data?.subject ?? (error ? 'Anteprima non disponibile' : 'Caricamento...')}</Text>
            </StackItem>
          </HStack>
          {caption && <Text type="supporting" color="secondary">{caption}</Text>}
          {error && <Text type="supporting" color="secondary">{error}</Text>}
        </VStack>
        <Divider />
        <AspectRatio ratio={ratio}>
          {data ? <iframe title="Anteprima email" srcDoc={data.html} sandbox="" style={frameStyle} /> : <Text color="secondary"> </Text>}
        </AspectRatio>
      </VStack>
    </Card>
  );
}
