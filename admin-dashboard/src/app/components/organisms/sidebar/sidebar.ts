import { Component, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule } from '@angular/router';
import { ContactItemComponent } from '../../molecules/contact-item/contact-item';
import { Contact } from '../../../services/chat';

@Component({
  selector: 'app-sidebar',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule, ContactItemComponent],
  templateUrl: './sidebar.html',
  styleUrl: './sidebar.css'
})
export class SidebarComponent {
  @Input() contacts: Contact[] = [];
  @Input() activeContact: Contact | null = null;
  @Input() loading: boolean = false;
  @Output() onContactSelect = new EventEmitter<Contact>();

  searchQuery = '';

  get filteredContacts(): Contact[] {
    if (!this.searchQuery.trim()) return this.contacts;
    const q = this.searchQuery.toLowerCase();
    return this.contacts.filter(c =>
      (c.profile_name || '').toLowerCase().includes(q) ||
      c.phone_number.includes(q)
    );
  }
}
