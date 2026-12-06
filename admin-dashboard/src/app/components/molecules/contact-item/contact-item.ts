import { Component, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';
import { BadgeComponent } from '../../atoms/badge/badge';
import { Contact } from '../../../services/chat';

@Component({
  selector: 'app-contact-item',
  standalone: true,
  imports: [CommonModule, BadgeComponent],
  templateUrl: './contact-item.html',
  styleUrl: './contact-item.css'
})
export class ContactItemComponent {
  @Input() contact!: Contact;
  @Input() isActive: boolean = false;
  @Output() onClick = new EventEmitter<Contact>();

  private gradients = [
    'linear-gradient(135deg, #667eea, #764ba2)',
    'linear-gradient(135deg, #f093fb, #f5576c)',
    'linear-gradient(135deg, #4facfe, #00f2fe)',
    'linear-gradient(135deg, #43e97b, #38f9d7)',
    'linear-gradient(135deg, #fa709a, #fee140)',
    'linear-gradient(135deg, #a18cd1, #fbc2eb)',
    'linear-gradient(135deg, #fccb90, #d57eeb)',
    'linear-gradient(135deg, #30cfd0, #330867)',
  ];

  get initial(): string {
    return (this.contact.profile_name || 'D')[0].toUpperCase();
  }

  get avatarGradient(): string {
    const code = (this.contact.phone_number || '').split('').reduce((a: any, c: any) => a + c.charCodeAt(0), 0);
    return this.gradients[code % this.gradients.length];
  }
}
