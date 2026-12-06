import { Component, Input, Output, EventEmitter, ElementRef, ViewChild, AfterViewChecked, OnChanges, SimpleChanges } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ButtonComponent } from '../../atoms/button/button';
import { Contact, ChatMessage } from '../../../services/chat';

@Component({
  selector: 'app-chat-window',
  standalone: true,
  imports: [CommonModule, FormsModule, ButtonComponent],
  templateUrl: './chat-window.html',
  styleUrl: './chat-window.css'
})
export class ChatWindowComponent implements AfterViewChecked, OnChanges {
  @Input() contact: Contact | null = null;
  @Input() messages: ChatMessage[] = [];
  @Input() isUpdatingStatus: boolean = false;
  @Input() isClosingChat: boolean = false;
  @Input() isTyping: boolean = false;

  @Output() onToggleStatus = new EventEmitter<void>();
  @Output() onSendMessage = new EventEmitter<string>();
  @Output() onCloseChat = new EventEmitter<void>();
  @Output() onAgentTyping = new EventEmitter<void>();

  @ViewChild('scrollMe') private myScrollContainer!: ElementRef;
  
  inputText: string = '';
  showCloseModal: boolean = false;

  private gradients = [
    'linear-gradient(135deg, #667eea, #764ba2)',
    'linear-gradient(135deg, #4facfe, #00f2fe)',
    'linear-gradient(135deg, #43e97b, #38f9d7)',
    'linear-gradient(135deg, #fa709a, #fee140)',
    'linear-gradient(135deg, #a18cd1, #fbc2eb)',
    'linear-gradient(135deg, #30cfd0, #330867)',
  ];

  get avatarGradient(): string {
    if (!this.contact) return this.gradients[0];
    const code = (this.contact.phone_number || '').split('').reduce((a: any, c: any) => a + c.charCodeAt(0), 0);
    return this.gradients[code % this.gradients.length];
  }

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['contact'] || changes['isClosingChat']) {
      if (!this.isClosingChat) {
        this.showCloseModal = false;
      }
    }
  }

  ngAfterViewChecked() {
    this.scrollToBottom();
  }

  scrollToBottom(): void {
    try {
      if (this.myScrollContainer) {
        this.myScrollContainer.nativeElement.scrollTop = this.myScrollContainer.nativeElement.scrollHeight;
      }
    } catch(err) { }
  }

  openCloseModal() {
    this.showCloseModal = true;
  }

  cancelCloseModal() {
    if (!this.isClosingChat) {
      this.showCloseModal = false;
    }
  }

  confirmClose() {
    this.showCloseModal = false;
    this.onCloseChat.emit();
  }

  onSubmit(e: Event) {
    e.preventDefault();
    if (this.inputText.trim()) {
      this.onSendMessage.emit(this.inputText);
      this.inputText = '';
    }
  }

  onInputTyping() {
    this.onAgentTyping.emit();
  }

  formatMessage(text: string): string {
    if (!text) return '';
    let formatted = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    formatted = formatted.replace(/\*(.*?)\*/g, '<strong>$1</strong>');
    formatted = formatted.replace(/\n/g, '<br>');
    return formatted;
  }
}

