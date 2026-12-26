import { useState } from 'react'

import { Button, IconButton } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Dialog } from '../../components/Dialog'
import { TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { OptionButton, Options } from '../../components/Options'
import type { Workshop } from '../../lib/workshops'

interface WorkshopMenuProps {
  workshop: Workshop
  /** El propio no se puede desactivar: nadie podría deshacerlo. */
  isOwn: boolean
  onRename: (name: string) => Promise<void>
  onDeactivate: () => Promise<void>
}

export function WorkshopMenu({ workshop, isOwn, onRename, onDeactivate }: WorkshopMenuProps) {
  const [open, setOpen] = useState<'menu' | 'rename' | 'deactivate' | null>(null)
  const close = () => setOpen(null)
  return (
    <>
      <IconButton icon="more" label="Más opciones" onClick={() => setOpen('menu')} />
      {open === 'menu' && (
        <Dialog title="Más opciones" onClose={close}>
          <Options>
            <OptionButton onClick={() => setOpen('rename')}>Cambiar el nombre</OptionButton>
          </Options>
          {workshop.is_active && !isOwn && (
            <Options>
              <OptionButton isDangerous onClick={() => setOpen('deactivate')}>
                Desactivar
              </OptionButton>
            </Options>
          )}
        </Dialog>
      )}
      {open === 'rename' && <Rename name={workshop.name} onRename={onRename} onClose={close} />}
      {open === 'deactivate' && (
        <Deactivate name={workshop.name} onDeactivate={onDeactivate} onClose={close} />
      )}
    </>
  )
}

interface RenameProps extends Pick<WorkshopMenuProps, 'onRename'> {
  name: string
  onClose: () => void
}

function Rename({ name, onRename, onClose }: RenameProps) {
  const [text, setText] = useState(name)
  const save = async () => {
    await onRename(text)
    onClose()
  }
  return (
    <Dialog title="Cambiar el nombre" onClose={onClose} isSticky>
      <Form fields={['name']} onSubmit={save}>
        {(isSending) => (
          <>
            <TextField
              label="Nombre del taller"
              name="name"
              value={text}
              onChange={setText}
              autoComplete="off"
              data-first
              required
            />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Guardando…' : 'Guardar'}
            </Button>
          </>
        )}
      </Form>
    </Dialog>
  )
}

interface DeactivateProps extends Pick<WorkshopMenuProps, 'onDeactivate'> {
  name: string
  onClose: () => void
}

function Deactivate({ name, onDeactivate, onClose }: DeactivateProps) {
  const deactivate = async () => {
    await onDeactivate()
    onClose()
  }
  return (
    <ConfirmDialog
      title="¿Desactivar el taller?"
      keep="Dejarlo activo"
      action="Desactivar"
      onConfirm={deactivate}
      onClose={onClose}
    >
      <p>Nadie de «{name}» podrá entrar, y quien esté dentro saldrá ahora mismo.</p>
      <p>No se borra nada: al reactivarlo, todo sigue ahí.</p>
    </ConfirmDialog>
  )
}
