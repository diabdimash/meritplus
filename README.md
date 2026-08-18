# Riser Suite

Enterprise-grade modular application for riser inspection management and reporting.

## Features

- 🔐 **Secure Authentication** - Session-based login with credential management
- 📊 **Disposition Reports** - Generate comprehensive Excel reports with inspection data
- 🏗️ **Modular Architecture** - Easily extensible for future modules
- ⚡ **High Performance** - Async processing with background job management
- 📈 **Real-time Progress** - Live updates on report generation
- 🎨 **Modern UI** - Clean, responsive interface built with NiceGUI

## Architecture

```
riser-suite/
├── main.py                          # Application entry point
├── config/                          # Configuration files
│   ├── settings.py                  # App settings
│   ├── sites.json                   # Site definitions
│   └── credentials.json             # User credentials (gitignored)
├── core/                            # Core functionality
│   ├── auth.py                      # Authentication
│   ├── api_client.py                # API communication
│   ├── job_manager.py               # Background job management
│   └── logger.py                    # Logging
├── modules/                         # Application modules
│   └── disposition/                 # Disposition report module
│       ├── module.py                # Main orchestrator
│       ├── data_processor.py        # Data processing
│       ├── excel_generator.py       # Excel generation
│       ├── image_handler.py         # Image handling
│       └── filters.py               # Filtering logic
├── ui/                              # User interface
│   ├── components/                  # Reusable UI components
│   │   ├── forms.py                 # Form components
│   │   ├── progress.py              # Progress display
│   │   └── cards.py                 # Card components
│   └── pages/                       # Application pages
│       ├── home.py                  # Home page
│       └── disposition.py           # Disposition page
└── outputs/                         # Generated reports
```

## Installation

1. **Clone the repository** (or extract the files)

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure sites**:
   - Edit `config/sites.json` to add or modify site definitions

4. **Prepare Excel template**:
   - Place your Excel template file in the root directory
   - Or upload it through the UI when generating reports

## Usage

1. **Start the application**:
   ```bash
   python main.py
   ```

2. **Access the web interface**:
   - Open your browser to `http://localhost:8080`

3. **Login**:
   - Enter your Merit system credentials
   - Optionally check "Remember credentials" for auto-login

4. **Generate a disposition report**:
   - Select one or more sites
   - Configure filters (year, condition thresholds)
   - Upload your Excel template
   - Click "Generate Report"
   - Monitor progress in the "Active Jobs" section

5. **Download results**:
   - Completed reports are saved in the `outputs/` directory
   - Download links will appear when jobs complete

## Configuration

### Settings (`config/settings.py`)

Key settings you can modify:

```python
PORT = 8080                          # Application port
DEBUG = True                         # Debug mode
DEFAULT_CONDITION_FILTER = 4         # Default sub-component condition
DEFAULT_RISER_CONDITION_FILTER = 4   # Default riser condition
DEFAULT_TARGET_YEAR = 2025           # Default filter year
MAX_CONCURRENT_JOBS = 3              # Maximum parallel jobs
```

### Sites (`config/sites.json`)

Add or modify sites:

```json
[
    {
        "id": "site-uuid-here",
        "name": "Site Name"
    }
]
```

## Security

- Credentials are stored locally in `config/credentials.json` (gitignored)
- Session cookies are managed securely
- No credentials are logged or transmitted insecurely

## Troubleshooting

### Connection Lost / UI Freezing

The application uses background job processing to prevent UI freezing:
- Long operations run in separate threads
- Progress updates occur asynchronously
- The UI remains responsive during processing

### Login Issues

- Verify Merit system is accessible
- Check credentials are correct
- Clear saved credentials and try again
- Check logs in `outputs/logs/` for detailed error messages

### Report Generation Errors

- Ensure Excel template is valid
- Verify site IDs are correct
- Check filter settings (e.g., year range)
- Review job error details in the "Active Jobs" section

## Development

### Adding New Modules

1. Create module directory: `modules/your_module/`
2. Implement module logic in `module.py`
3. Create UI page in `ui/pages/your_module.py`
4. Register route in `main.py`
5. Add module card to home page

### Extending Functionality

- **Filters**: Add new filter functions in `modules/disposition/filters.py`
- **Data Processing**: Extend `DataProcessor` in `data_processor.py`
- **UI Components**: Create reusable components in `ui/components/`

## Best Practices

1. **Always use background jobs** for long-running operations
2. **Update job progress** regularly to inform users
3. **Handle errors gracefully** with try-catch blocks
4. **Log important events** using the logger
5. **Validate inputs** before processing
6. **Clean up resources** (files, images) after use

## Performance Tips

- Use async/await for I/O operations
- Batch API requests where possible
- Clean up old jobs regularly
- Optimize image processing
- Use connection pooling for API requests

## Version

Current version: 1.0.0

## Support

For issues or questions:
1. Check logs in `outputs/logs/`
2. Review job error details in UI
3. Consult this README
4. Contact system administrator

## License

Proprietary - Internal use only
