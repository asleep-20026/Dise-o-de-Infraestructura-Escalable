import { Component, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';
import { SidebarComponent } from '../../organisms/sidebar/sidebar';
import { ChatWindowComponent } from '../../organisms/chat-window/chat-window';
import { Contact, ChatMessage } from '../../../services/chat';

@Component({
  selector: 'app-dashboard-template',
  standalone: true,
  imports: [CommonModule, SidebarComponent, ChatWindowComponent],
  templateUrl: './dashboard-template.html',
  styleUrl: './dashboard-template.css'
})
export class DashboardTemplateComponent {
  @Input() contacts: Contact[] = [];
  @Input() activeContact: Contact | null = null;
  @Input() messages: ChatMessage[] = [];
  @Input() loading: boolean = true;
  @Input() isUpdatingStatus: boolean = false;
  @Input() isClosingChat: boolean = false;
  @Input() isTyping: boolean = false;
  @Input() toast: { text: string; type: 'success' | 'warning' | 'info' } | null = null;
  
  @Output() onContactSelect = new EventEmitter<Contact>();
  @Output() onToggleStatus = new EventEmitter<void>();
  @Output() onSendMessage = new EventEmitter<string>();
  @Output() onCloseChat = new EventEmitter<void>();
  @Output() onAgentTyping = new EventEmitter<void>();
}
