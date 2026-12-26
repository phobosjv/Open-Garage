import { useState } from 'react'

import { IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { OptionButton, Options } from '../../components/Options'
import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi } from '../../lib/documents'
import { useRole } from '../../lib/session'
import { useSending } from '../../lib/use-sending'
import { canManage } from './document-draft'
import { AskToStopSharing, ShareDialog, StopSharingDialog } from './SharingDialogs'

type Question = 'sharing' | 'trash'

interface DocumentMenuProps {
  /** Uno del taller que no está en la papelera. */
  document: DocumentResponse
  onShared: (isShared: boolean) => void
  /** Lo envía a la papelera. Si se consigue, este menú ya no sale. */
  onTrash: () => Promise<void>
}

type InDialog<Props> = Props & { onClose: () => void }

export function DocumentMenu(props: DocumentMenuProps) {
  const [open, setOpen] = useState<'menu' | Question | null>(null)
  const close = () => setOpen(null)
  return (
    <>
      <IconButton icon="more" label="Más opciones" onClick={() => setOpen('menu')} />
      {open === 'menu' && <Menu {...props} onAsk={setOpen} onClose={close} />}
      {open === 'sharing' && <SharingQuestion {...props} onClose={close} />}
      {open === 'trash' && <TrashQuestion {...props} onClose={close} />}
    </>
  )
}

interface MenuProps extends Omit<DocumentMenuProps, 'onShared'> {
  onAsk: (question: Question) => void
}

function Menu({ document, onTrash, onAsk, onClose }: InDialog<MenuProps>) {
  const { is_shared } = document
  const isManager = canManage(document, useRole())
  const { isSending, error, send } = useSending()
  return (
    <Dialog title="Más opciones" onClose={onClose}>
      {error && <ErrorNotice error={error} />}
      {isManager && (
        <Options>
          <OptionButton onClick={() => onAsk('sharing')}>
            {is_shared ? 'Dejar de compartir' : 'Compartir'}
          </OptionButton>
        </Options>
      )}
      <Options>
        <OptionButton
          isDangerous
          disabled={isSending}
          onClick={() => (is_shared ? onAsk('trash') : void send(onTrash))}
        >
          Enviar a la papelera
        </OptionButton>
      </Options>
    </Dialog>
  )
}

function SharingQuestion({ document, onShared, onClose }: InDialog<DocumentMenuProps>) {
  const { id, is_shared } = document
  const change = async () => {
    await (is_shared ? documentsApi.unshare(id) : documentsApi.share(id))
    onClose()
    onShared(!is_shared)
  }
  if (is_shared) return <StopSharingDialog onConfirm={change} onClose={onClose} />
  return <ShareDialog document={document} onConfirm={change} onClose={onClose} />
}

/** Uno compartido no se envía sin dejar de compartirlo antes (DOC-R012). */
function TrashQuestion({ document, onShared, onTrash, onClose }: InDialog<DocumentMenuProps>) {
  const isManager = canManage(document, useRole())
  const stopSharingAndTrash = async () => {
    await documentsApi.unshare(document.id)
    // Si lo siguiente falla, la ficha ya dice la verdad.
    onShared(false)
    await onTrash()
  }
  if (!isManager) return <AskToStopSharing onClose={onClose} />
  return <StopSharingDialog toTrash onConfirm={stopSharingAndTrash} onClose={onClose} />
}
