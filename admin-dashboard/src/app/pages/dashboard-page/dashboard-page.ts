import { Component, OnInit, OnDestroy, ChangeDetectorRef, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Subscription } from 'rxjs';
import { DashboardTemplateComponent } from '../../components/templates/dashboard-template/dashboard-template';
import { ChatService, Contact, ChatMessage, WsEvent } from '../../services/chat';

@Component({
  selector: 'app-dashboard-page',
  standalone: true,
  imports: [CommonModule, DashboardTemplateComponent],
  templateUrl: './dashboard-page.html'
})
export class DashboardPageComponent implements OnInit, OnDestroy {
  contacts: Contact[] = [];
  activeContact: Contact | null = null;
  messages: ChatMessage[] = [];
  loading: boolean = true;
  isUpdatingStatus: boolean = false;
  isClosingChat: boolean = false;
  isTyping: boolean = false;
  toast: { text: string; type: 'success' | 'warning' | 'info' } | null = null;
  
  private toastTimeout: any = null;
  private wsSubscription!: Subscription;
  private cdr = inject(ChangeDetectorRef);

  constructor(private chatService: ChatService) {}

  ngOnInit() {
    this.fetchContacts();
    
    // Suscripción reactiva a eventos del WebSocket
    this.wsSubscription = this.chatService.wsEvents$.subscribe((event: WsEvent) => {
      this.handleWsEvent(event);
    });
  }

  ngOnDestroy() {
    if (this.wsSubscription) {
      this.wsSubscription.unsubscribe();
    }
    if (this.toastTimeout) {
      clearTimeout(this.toastTimeout);
    }
  }

  showToast(text: string, type: 'success' | 'warning' | 'info' = 'info') {
    if (this.toastTimeout) {
      clearTimeout(this.toastTimeout);
    }
    this.toast = { text, type };
    this.cdr.markForCheck();
    this.toastTimeout = setTimeout(() => {
      this.toast = null;
      this.cdr.markForCheck();
    }, 4000);
  }

  handleWsEvent(event: WsEvent) {
    if (event.type === 'TYPING' && event.phone_number) {
      if (this.activeContact?.phone_number === event.phone_number) {
        this.isTyping = true;
        this.cdr.markForCheck();
      }
    }
    else if (event.type === 'NEW_MESSAGE' && event.phone_number && event.message) {
      if (this.activeContact?.phone_number === event.phone_number) {
        this.messages = [...this.messages, event.message];
        this.isTyping = false; // Detener typing cuando llega el mensaje
      }
      
      this.moveContactToTop(event.phone_number);
      this.cdr.markForCheck();
    } 
    else if (event.type === 'CONTACT_UPDATED' && event.phone_number && event.bot_status) {
      const contactIndex = this.contacts.findIndex(c => c.phone_number === event.phone_number);
      if (contactIndex > -1) {
        this.contacts[contactIndex].bot_status = event.bot_status;
        this.contacts = [...this.contacts]; // Trigger re-render
      }
      
      // Actualizar si es el contacto activo
      if (this.activeContact?.phone_number === event.phone_number) {
        this.activeContact = { ...this.activeContact, bot_status: event.bot_status };
      }
      this.cdr.markForCheck();
    }
    else if (event.type === 'CHAT_CLOSED' && event.phone_number) {
      // Limpiar chat localmente y cerrar la ventana si es el contacto activo
      if (this.activeContact?.phone_number === event.phone_number) {
        this.messages = [];
        this.activeContact = null;
      }
      // Asegurarse de que en la lista de contactos vuelva a bot_active
      const contactIndex = this.contacts.findIndex(c => c.phone_number === event.phone_number);
      if (contactIndex > -1) {
        this.contacts[contactIndex].bot_status = 'bot_active';
        this.contacts = [...this.contacts];
      }
      this.cdr.markForCheck();
    }
  }

  moveContactToTop(phoneNumber: string) {
    const contactIndex = this.contacts.findIndex(c => c.phone_number === phoneNumber);
    if (contactIndex > -1) {
      const contact = this.contacts.splice(contactIndex, 1)[0];
      this.contacts = [contact, ...this.contacts];
    } else {
      // Si es un contacto nuevo, recargamos la lista
      this.fetchContacts();
    }
  }

  fetchContacts() {
    this.chatService.getContacts().subscribe({
      next: (res: any) => {
        this.contacts = res.contacts || [];
        this.loading = false;
        this.cdr.markForCheck();
      },
      error: (err: any) => {
        console.error('Error fetching contacts:', err);
        this.loading = false;
        this.cdr.markForCheck();
      }
    });
  }

  fetchChat(phone: string) {
    this.chatService.getChatHistory(phone).subscribe({
      next: (res: any) => {
        this.messages = res.messages || [];
        this.cdr.markForCheck();
      },
      error: (err: any) => console.error('Error fetching chat:', err)
    });
  }

  handleContactSelect(contact: Contact) {
    this.activeContact = contact;
    this.fetchChat(contact.phone_number);
    this.cdr.markForCheck();
  }

  handleToggleStatus() {
    if (!this.activeContact || this.isUpdatingStatus) return;
    this.isUpdatingStatus = true;
    this.cdr.markForCheck();
    const newStatus = this.activeContact.bot_status === 'bot_active' ? 'human_handoff' : 'bot_active';
    
    this.chatService.updateStatus(this.activeContact.phone_number, newStatus).subscribe({
      next: () => {
        this.isUpdatingStatus = false;
        
        // Actualizar localmente de forma inmediata para UI responsiva
        if (this.activeContact) {
            this.activeContact = { ...this.activeContact, bot_status: newStatus };
        }
        
        // También actualizar en la lista de contactos localmente
        const contactIndex = this.contacts.findIndex(c => c.phone_number === this.activeContact?.phone_number);
        if (contactIndex > -1) {
            this.contacts[contactIndex].bot_status = newStatus;
            this.contacts = [...this.contacts];
        }

        if (newStatus === 'human_handoff') {
          this.showToast('⏸ Modo Humano activado: KhronosGen pausado para este cliente.', 'warning');
        } else {
          this.showToast('🤖 KhronosGen reactivado: Atendiendo automáticamente.', 'success');
        }
        this.cdr.markForCheck();
      },
      error: (err: any) => {
        this.isUpdatingStatus = false;
        this.showToast('Error al cambiar el estado del bot', 'warning');
        this.cdr.markForCheck();
        console.error('Error updating status:', err);
      }
    });
  }

  handleSendMessage(msg: string) {
    if (!this.activeContact) return;
    
    // El WS actualizará el chat localmente al recibir NEW_MESSAGE
    this.chatService.sendMessage(this.activeContact.phone_number, msg).subscribe({
      error: (err: any) => {
        this.showToast('Error al enviar el mensaje a WhatsApp', 'warning');
        console.error('Error sending message:', err);
      }
    });
  }

  handleCloseChat() {
    if (!this.activeContact || this.isClosingChat) return;
    this.isClosingChat = true;
    const phoneToClose = this.activeContact.phone_number;
    this.cdr.markForCheck();
    
    // Llamar al endpoint de cierre
    this.chatService.closeChat(phoneToClose).subscribe({
      next: () => {
        this.isClosingChat = false;
        this.messages = [];
        this.activeContact = null; // Cierra la ventana del chat activo
        this.showToast('✅ Conversación cerrada y finalizada exitosamente.', 'success');
        this.cdr.markForCheck();
      },
      error: (err: any) => {
        this.isClosingChat = false;
        this.showToast('Error al cerrar la conversación.', 'warning');
        this.cdr.markForCheck();
        console.error('Error closing chat:', err);
      }
    });
  }

  private lastTypingSent: number = 0;

  handleAgentTyping() {
    if (!this.activeContact || this.activeContact.bot_status === 'bot_active') return;
    
    const now = Date.now();
    // Enviar a la API solo si han pasado más de 5 segundos desde el último envío
    if (now - this.lastTypingSent > 5000) {
      this.lastTypingSent = now;
      this.chatService.sendTypingIndicator(this.activeContact.phone_number).subscribe({
        error: (err: any) => console.error('Error sending typing indicator:', err)
      });
    }
  }
}
