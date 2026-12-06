import { Component, Input, Output, EventEmitter } from '@angular/core';
import { CommonModule } from '@angular/common';

@Component({
  selector: 'app-button',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './button.html',
  styleUrl: './button.css'
})
export class ButtonComponent {
  @Input() type: 'primary' | 'warning' | 'danger' | 'secondary' | 'icon-only' = 'primary';
  @Input() disabled: boolean = false;
  @Input() loading: boolean = false;
  @Input() loadingText?: string;
  @Output() onClick = new EventEmitter<void>();

  handleClick(e: Event) {
    if (!this.disabled && !this.loading) {
      this.onClick.emit();
    }
  }
}
