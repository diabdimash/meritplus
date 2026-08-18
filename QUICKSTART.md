# Quick Start Guide

Get started with Riser Suite in 5 minutes!

## Prerequisites

- Python 3.8 or higher
- pip (Python package manager)
- Access to Merit system

## Installation

1. **Navigate to the application directory**:
   ```bash
   cd riser-suite
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

## First Run

1. **Start the application**:
   ```bash
   python main.py
   ```
   
   Or use the run script:
   ```bash
   python run.py
   ```

2. **Open your browser**:
   - The application will automatically open at `http://localhost:8080`
   - If it doesn't, manually navigate to this URL

3. **Login**:
   - Click on "Disposition Report" module
   - Enter your Merit system email and password
   - Check "Remember credentials" if you want auto-login next time
   - Click "Login"

## Generate Your First Report

1. **Select Sites**:
   - In the "Site Selection" section, choose one or more sites from the dropdown
   - You can select multiple sites by clicking multiple options

2. **Configure Filters**:
   - **Filter by Year**: Check this to only include inspections from a specific year
   - **Target Year**: Set the year you want to filter by (default: 2025)
   - **Filter by Riser Condition**: Check this to filter by riser condition status
   - **Minimum Riser Condition**: Set threshold (0-5, default: 4)
   - **Minimum Sub-Component Condition**: Set sub-component threshold (0-5, default: 4)

3. **Upload Template**:
   - Click "Upload Excel Template"
   - Select your Excel template file (*.xlsx)
   - You should see "Template uploaded: [filename]"

4. **Generate**:
   - Click "Generate Report"
   - Monitor progress in the "Active Jobs" section below
   - Wait for the job to complete (status will change to "Completed")

5. **Download**:
   - Once complete, find your report in the `outputs/` directory
   - The filename will be `disposition_report_[year].xlsx`

## Common Tasks

### Change Sites

Edit `config/sites.json` to add or modify sites:

```json
[
    {
        "id": "your-site-uuid-here",
        "name": "Your Site Name"
    }
]
```

### Adjust Default Settings

Edit `config/settings.py` to change default values:

```python
DEFAULT_CONDITION_FILTER = 4
DEFAULT_RISER_CONDITION_FILTER = 4
DEFAULT_TARGET_YEAR = 2025
```

### Clear Saved Credentials

Click "Clear Saved" on the login page, or delete `config/credentials.json`

## Troubleshooting

### "Connection Lost" Message

- The app uses background processing to prevent this
- If it happens, refresh the page and try again
- Check logs in `outputs/logs/` for details

### Login Fails

- Verify Merit system is accessible
- Check your credentials
- Try clearing saved credentials and re-entering

### No Inspections Found

- Check if the selected sites have inspections
- Adjust filter criteria (year, condition thresholds)
- Verify site IDs in `config/sites.json` are correct

### Template Upload Issues

- Ensure template is a valid .xlsx file
- Check that template has required sheets:
  - "Temp" (template sheet)
  - "Joint Overview & Summary" (overview sheet)

## Tips

1. **Start Simple**: First run with default settings and a single site
2. **Monitor Jobs**: Watch the "Active Jobs" section for progress
3. **Check Logs**: Review `outputs/logs/` for detailed information
4. **Save Credentials**: Use "Remember credentials" for convenience
5. **Filter Wisely**: Adjust filters to get the data you need

## Next Steps

- Read the full [README.md](README.md) for detailed documentation
- Explore the UI and experiment with different filter settings
- Customize site configurations for your needs
- Check job logs for insights into processing

## Support

For issues:
1. Check the logs in `outputs/logs/riser_suite_[date].log`
2. Review job error details in the UI
3. Consult the full README.md
4. Contact your system administrator

---

**Happy reporting! 🚀**
